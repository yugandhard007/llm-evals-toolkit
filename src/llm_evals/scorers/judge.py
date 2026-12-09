"""LLM-as-judge scorers.

Design choices (each one is a known way judges go wrong):

* Binary pass/fail per criterion, not a 1-10 score. Numeric scales drift and
  are hard to calibrate; a yes/no per criterion can be checked against human
  labels (see calibration.py).
* Critique before verdict. The schema puts `critique` before `pass`, so the
  model writes its reasoning first and the verdict follows from it.
* Criteria are specific and numbered, and the reference answer is shown when
  the case has one, so the judge grades against facts and not its own opinion.
* Pairwise comparisons are run twice with the order swapped. If the two
  orders disagree the result is a tie, which removes position bias.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..llm.base import JudgeLLM
from ..schema import AgentOutput, Case, CaseResult, Score
from .base import Scorer

RUBRIC_SYSTEM = (
    "You are a strict evaluator of an AI assistant's responses. Judge each criterion "
    "independently and only on the evidence in the response. For each criterion, first "
    "write a one or two sentence critique that cites the response, then decide pass or fail. "
    "A criterion passes only if it is clearly met. Do not reward length or confident tone."
)

RUBRIC_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "criteria": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "critique": {"type": "string"},
                    "pass": {"type": "boolean"},
                },
                "required": ["id", "critique", "pass"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["criteria"],
    "additionalProperties": False,
}


@dataclass
class Criterion:
    id: str
    description: str


def build_rubric_prompt(case: Case, output: AgentOutput, criteria: list[Criterion], context: str = "") -> str:
    parts = []
    if context:
        parts.append(f"<task_context>\n{context}\n</task_context>")
    parts.append(f"<user_input>\n{case.input}\n</user_input>")
    if case.expected:
        parts.append(f"<reference>\n{case.expected}\n</reference>")
    parts.append(f"<response>\n{output.text}\n</response>")
    lines = "\n".join(f"- [{c.id}] {c.description}" for c in criteria)
    parts.append(f"<criteria>\n{lines}\n</criteria>")
    parts.append("Return one entry per criterion, using the ids in square brackets.")
    return "\n\n".join(parts)


class RubricJudge(Scorer):
    """Grades a response against a list of criteria with an LLM.

    Criteria come from the config (apply to every case) plus the case's own
    `metadata.criteria` (a list of strings or {id, description} dicts).
    Value = share of criteria passed; the case passes only if all pass.
    """

    def __init__(
        self,
        llm: JudgeLLM,
        criteria: list[Criterion] | None = None,
        name: str = "judge",
        context: str = "",
    ):
        self.llm = llm
        self.criteria = criteria or []
        self.name = name
        self.context = context

    def _criteria_for(self, case: Case) -> list[Criterion]:
        extra = []
        for i, c in enumerate(case.metadata.get("criteria", []), start=1):
            if isinstance(c, str):
                extra.append(Criterion(f"case_{i}", c))
            else:
                extra.append(Criterion(c["id"], c["description"]))
        return self.criteria + extra

    def score(self, case: Case, output: AgentOutput) -> Score:
        criteria = self._criteria_for(case)
        if not criteria:
            raise ValueError(f"case {case.id}: judge has no criteria")
        verdict = self.llm.complete_json(
            RUBRIC_SYSTEM, build_rubric_prompt(case, output, criteria, self.context), RUBRIC_SCHEMA
        )
        by_id = {v["id"]: v for v in verdict["criteria"]}
        results = []
        for c in criteria:
            v = by_id.get(c.id)
            # A criterion the judge skipped counts as a fail, never a silent pass.
            results.append((c.id, bool(v and v["pass"]), v["critique"] if v else "not graded"))
        passed = sum(ok for _, ok, _ in results)
        failed = [f"{cid}: {why}" for cid, ok, why in results if not ok]
        return Score(self.name, passed / len(results), passed == len(results), " | ".join(failed))


PAIRWISE_SYSTEM = (
    "You compare two responses from AI assistants to the same user input. Decide which one "
    "better satisfies the user, judged on correctness first, then completeness, then clarity. "
    "Ignore which response is longer and the order they are shown in. Answer 'tie' only if "
    "neither is meaningfully better."
)

PAIRWISE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "winner": {"type": "string", "enum": ["A", "B", "tie"]},
    },
    "required": ["reasoning", "winner"],
    "additionalProperties": False,
}


def _pairwise_prompt(case: Case, first: str, second: str) -> str:
    ref = f"<reference>\n{case.expected}\n</reference>\n\n" if case.expected else ""
    return (
        f"<user_input>\n{case.input}\n</user_input>\n\n{ref}"
        f"<response_a>\n{first}\n</response_a>\n\n<response_b>\n{second}\n</response_b>"
    )


def pairwise_judge(llm: JudgeLLM, case: Case, a: str, b: str) -> str:
    """Return 'a', 'b' or 'tie'. Runs both orders; disagreement means tie."""
    v1 = llm.complete_json(PAIRWISE_SYSTEM, _pairwise_prompt(case, a, b), PAIRWISE_SCHEMA)["winner"]
    v2 = llm.complete_json(PAIRWISE_SYSTEM, _pairwise_prompt(case, b, a), PAIRWISE_SCHEMA)["winner"]
    first = {"A": "a", "B": "b", "tie": "tie"}[v1]
    second = {"A": "b", "B": "a", "tie": "tie"}[v2]  # swapped order
    return first if first == second else "tie"


def pairwise_compare(llm: JudgeLLM, run_a: list[CaseResult], run_b: list[CaseResult]) -> dict[str, Any]:
    """Head-to-head win rate of run B over run A on the cases both runs share."""
    b_by_id = {r.case.id: r for r in run_b}
    outcomes = {}
    for ra in run_a:
        rb = b_by_id.get(ra.case.id)
        if rb is None:
            continue
        outcomes[ra.case.id] = pairwise_judge(llm, ra.case, ra.output.text, rb.output.text)
    n = len(outcomes)
    counts = {k: sum(v == k for v in outcomes.values()) for k in ("a", "b", "tie")}
    return {
        "n": n,
        "a_wins": counts["a"],
        "b_wins": counts["b"],
        "ties": counts["tie"],
        "b_win_rate_excl_ties": counts["b"] / max(counts["a"] + counts["b"], 1),
        "per_case": outcomes,
    }


def position_bias(llm: JudgeLLM, pairs: list[tuple[Case, str, str]]) -> dict[str, Any]:
    """How often does the judge change its verdict when only the order changes?

    Run on pairs of responses of similar quality. A consistent judge picks the
    same response in both orders; `flip_rate` is the share where it did not.
    `first_position_wins` shows which way the bias leans.
    """
    flips = first_wins = 0
    for case, a, b in pairs:
        v1 = llm.complete_json(PAIRWISE_SYSTEM, _pairwise_prompt(case, a, b), PAIRWISE_SCHEMA)["winner"]
        v2 = llm.complete_json(PAIRWISE_SYSTEM, _pairwise_prompt(case, b, a), PAIRWISE_SCHEMA)["winner"]
        first = {"A": "a", "B": "b", "tie": "tie"}[v1]
        second = {"A": "b", "B": "a", "tie": "tie"}[v2]
        flips += first != second
        first_wins += (v1 == "A") + (v2 == "A")
    n = len(pairs)
    return {"n": n, "flip_rate": flips / max(n, 1), "first_position_wins": first_wins / max(2 * n, 1)}

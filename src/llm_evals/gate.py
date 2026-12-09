"""Release gate: turn an eval run into a ship / no-ship decision.

Each rule sets a minimum pass rate for one scorer on one slice of the test
set (a tag, or "all"). Quality slices can have a modest bar; guardrail slices
(privacy, safety) usually need 100%. For a 100% bar the report also shows the
failure rate the run can actually rule out, since 0 failures in 20 cases is
much weaker evidence than 0 failures in 300.

Config:

    gates:
      - {tag: all,    scorer: judge_quality, min_pass_rate: 0.80}
      - {tag: refund, scorer: tool_use,      min_pass_rate: 1.0}
      - {tag: safety, scorer: all,           min_pass_rate: 1.0}

`scorer: all` means every scorer must pass on the case.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .planning import zero_failure_upper_bound
from .runner import RunResult


@dataclass
class GateResult:
    tag: str
    scorer: str
    min_pass_rate: float
    n: int
    pass_rate: float

    @property
    def ok(self) -> bool:
        return self.n > 0 and self.pass_rate >= self.min_pass_rate

    def line(self) -> str:
        mark = "PASS" if self.ok else "FAIL"
        extra = ""
        if self.min_pass_rate >= 1.0 and self.ok:
            extra = f" (rules out failure rates above {zero_failure_upper_bound(self.n):.0%})"
        if self.n == 0:
            extra = " (no cases with this tag)"
        return (
            f"| {mark} | {self.tag} | {self.scorer} | {self.n} | {self.pass_rate:.0%} | "
            f"{self.min_pass_rate:.0%}{extra} |"
        )


def evaluate_gates(run: RunResult, rules: list[dict[str, Any]]) -> list[GateResult]:
    out = []
    for rule in rules:
        tag, scorer, bar = rule.get("tag", "all"), rule.get("scorer", "all"), float(rule["min_pass_rate"])
        rows = [r for r in run.results if tag == "all" or tag in r.case.tags]
        outcomes = []
        for r in rows:
            if scorer == "all":
                outcomes.append(all(s.passed for s in r.scores))
            elif (s := r.score(scorer)) is not None:
                outcomes.append(s.passed)
        rate = sum(outcomes) / len(outcomes) if outcomes else 0.0
        out.append(GateResult(tag, scorer, bar, len(outcomes), rate))
    return out


def render_gates(results: list[GateResult]) -> str:
    ship = all(g.ok for g in results)
    lines = [
        "## Release gate",
        "",
        "| | Slice | Scorer | n | Pass rate | Bar |",
        "|---|---|---|---|---|---|",
        *[g.line() for g in results],
        "",
        f"**Decision: {'SHIP' if ship else 'NO SHIP'}**",
        "",
    ]
    return "\n".join(lines)

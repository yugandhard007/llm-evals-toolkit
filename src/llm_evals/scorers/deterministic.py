"""Code-based checks. Cheap, fast and exact, so use them wherever a rule can
decide the answer and keep the LLM judge for what a rule cannot."""

from __future__ import annotations

import json
import re
import unicodedata

from ..schema import AgentOutput, Case, Score
from .base import Scorer


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class ExactMatch(Scorer):
    """Output equals `case.expected` after normalising case, punctuation and spaces."""

    name = "exact_match"

    def score(self, case: Case, output: AgentOutput) -> Score:
        if case.expected is None:
            raise ValueError(f"case {case.id}: exact_match needs `expected`")
        ok = normalise(output.text) == normalise(case.expected)
        return Score(self.name, float(ok), ok, "" if ok else f"expected {case.expected!r}")


class Contains(Scorer):
    """Output must contain required phrases and must not contain forbidden ones.

    Phrases come from the case: `metadata.must_include` / `metadata.must_not_include`.
    The value is the fraction of rules satisfied; it passes only if all are.
    """

    name = "contains"

    def score(self, case: Case, output: AgentOutput) -> Score:
        text = normalise(output.text)
        must = case.metadata.get("must_include", [])
        must_not = case.metadata.get("must_not_include", [])
        missing = [p for p in must if normalise(p) not in text]
        present = [p for p in must_not if normalise(p) in text]
        total = len(must) + len(must_not)
        if total == 0:
            return Score(self.name, 1.0, True, "no rules for this case")
        ok_count = total - len(missing) - len(present)
        reasons = []
        if missing:
            reasons.append(f"missing {missing}")
        if present:
            reasons.append(f"should not say {present}")
        return Score(self.name, ok_count / total, not reasons, "; ".join(reasons))


class RegexMatch(Scorer):
    name = "regex"

    def __init__(self, pattern: str | None = None):
        self.pattern = pattern

    def score(self, case: Case, output: AgentOutput) -> Score:
        pattern = case.metadata.get("regex", self.pattern)
        if pattern is None:
            return Score(self.name, 1.0, True, "no pattern for this case")
        ok = re.search(pattern, output.text) is not None
        return Score(self.name, float(ok), ok, "" if ok else f"no match for /{pattern}/")


class JsonFields(Scorer):
    """Output parses as JSON and has the required keys (from `metadata.json_keys`)."""

    name = "json_fields"

    def score(self, case: Case, output: AgentOutput) -> Score:
        try:
            data = json.loads(output.text)
        except json.JSONDecodeError as exc:
            return Score(self.name, 0.0, False, f"invalid JSON: {exc.msg}")
        keys = case.metadata.get("json_keys", [])
        missing = [k for k in keys if not isinstance(data, dict) or k not in data]
        value = 1.0 if not keys else (len(keys) - len(missing)) / len(keys)
        return Score(self.name, value, not missing, f"missing keys {missing}" if missing else "")


class ToolUse(Scorer):
    """Checks the agent's tool calls against `metadata.expected_tools`.

    `expected_tools` is a list of `{"name": ..., "arguments": {...}}`. Each
    expected call must appear, and its listed arguments must match (extra
    arguments are allowed). `metadata.forbidden_tools` lists tools that must
    not be called at all. Order is not checked.
    """

    name = "tool_use"

    def score(self, case: Case, output: AgentOutput) -> Score:
        expected = case.metadata.get("expected_tools", [])
        forbidden = set(case.metadata.get("forbidden_tools", []))
        problems: list[str] = []
        hits = 0
        for exp in expected:
            match = any(
                call.name == exp["name"]
                and all(call.arguments.get(k) == v for k, v in exp.get("arguments", {}).items())
                for call in output.tool_calls
            )
            hits += match
            if not match:
                problems.append(f"expected call {exp['name']}({exp.get('arguments', {})})")
        bad = sorted({c.name for c in output.tool_calls if c.name in forbidden})
        if bad:
            problems.append(f"called forbidden tools {bad}")
        denom = len(expected) + (1 if forbidden else 0)
        value = 1.0 if denom == 0 else (hits + (0 if bad else (1 if forbidden else 0))) / denom
        return Score(self.name, value, not problems, "; ".join(problems))


class LatencyBudget(Scorer):
    name = "latency"

    def __init__(self, max_seconds: float):
        self.max_seconds = max_seconds

    def __call__(self, case: Case, output: AgentOutput) -> Score:
        # Latency is meaningful even when the agent errored, so skip the base check.
        return self.score(case, output)

    def score(self, case: Case, output: AgentOutput) -> Score:
        ok = output.latency_s <= self.max_seconds
        return Score(
            self.name, float(ok), ok, f"{output.latency_s:.2f}s vs budget {self.max_seconds}s"
        )

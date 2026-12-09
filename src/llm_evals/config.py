"""Build a runnable eval from a YAML file, so a new agent needs a config and a
dataset, not new code."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .dataset import load_cases
from .llm.base import JudgeLLM, make_llm
from .schema import Case
from .scorers import (
    Contains,
    Criterion,
    ExactMatch,
    JsonFields,
    LatencyBudget,
    RegexMatch,
    RubricJudge,
    Scorer,
    ToolUse,
)
from .targets import Target, http_target, python_target


@dataclass
class EvalConfig:
    name: str
    cases: list[Case]
    target: Target
    scorers: list[Scorer]
    judge_llm: JudgeLLM | None
    workers: int
    output_dir: Path
    labels_path: Path | None
    raw: dict[str, Any]


def _build_target(spec: dict[str, Any], base: Path) -> Target:
    kind = spec["type"]
    if kind == "python":
        # Let `function: agent:answer` find agent.py next to the config file.
        if str(base) not in sys.path:
            sys.path.insert(0, str(base))
        return python_target(spec["function"])
    if kind == "http":
        return http_target(spec["url"], timeout_s=spec.get("timeout_s", 120))
    raise ValueError(f"Unknown target type: {kind}")


def _build_scorer(spec: dict[str, Any], judge_llm: JudgeLLM | None) -> Scorer:
    kind = spec["type"]
    simple = {"exact_match": ExactMatch, "contains": Contains, "json_fields": JsonFields, "tool_use": ToolUse}
    if kind in simple:
        return simple[kind]()
    if kind == "regex":
        return RegexMatch(spec.get("pattern"))
    if kind == "latency":
        return LatencyBudget(spec["max_seconds"])
    if kind == "judge":
        if judge_llm is None:
            raise ValueError("a `judge` scorer needs a top-level `judge:` block")
        criteria = [Criterion(c["id"], c["description"]) for c in spec.get("criteria", [])]
        return RubricJudge(judge_llm, criteria, name=spec.get("name", "judge"), context=spec.get("context", ""))
    raise ValueError(f"Unknown scorer type: {kind}")


def load_config(path: str | Path, judge_override: str | None = None) -> EvalConfig:
    path = Path(path)
    raw = yaml.safe_load(path.read_text())
    base = path.parent

    def rel(p: str) -> Path:
        q = Path(p)
        return q if q.is_absolute() else (base / q)

    judge_spec = dict(raw.get("judge") or {})
    if judge_override:
        judge_spec["provider"] = judge_override
        judge_spec.pop("model", None)
    judge_llm = make_llm(**judge_spec) if judge_spec else None

    return EvalConfig(
        name=raw["name"],
        cases=load_cases(rel(raw["dataset"])),
        target=_build_target(raw["target"], base.resolve()),
        scorers=[_build_scorer(s, judge_llm) for s in raw["scorers"]],
        judge_llm=judge_llm,
        workers=raw.get("workers", 4),
        output_dir=rel(raw.get("output_dir", "runs")),
        labels_path=rel(raw["human_labels"]) if raw.get("human_labels") else None,
        raw=raw,
    )

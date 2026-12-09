"""Core data types shared by every part of the toolkit.

Everything is a plain dataclass so results can be written to JSON and read back
without any custom serialisation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Case:
    """One test case: what we send to the agent and what we expect back."""

    id: str
    input: str
    expected: str | None = None  # reference answer, if there is one
    tags: list[str] = field(default_factory=list)  # e.g. ["refund", "edge-case"]
    metadata: dict[str, Any] = field(default_factory=dict)  # scorer-specific extras

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Case":
        known = {"id", "input", "expected", "tags", "metadata"}
        extra = {k: v for k, v in d.items() if k not in known}
        return cls(
            id=str(d["id"]),
            input=d["input"],
            expected=d.get("expected"),
            tags=list(d.get("tags", [])),
            metadata={**extra, **d.get("metadata", {})},
        )


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentOutput:
    """What the agent under test returned for one case."""

    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    latency_s: float = 0.0
    cost_usd: float | None = None
    error: str | None = None  # set when the agent raised or the HTTP call failed

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AgentOutput":
        return cls(
            text=d.get("text", ""),
            tool_calls=[ToolCall(**t) for t in d.get("tool_calls", [])],
            latency_s=d.get("latency_s", 0.0),
            cost_usd=d.get("cost_usd"),
            error=d.get("error"),
        )


@dataclass
class Score:
    """The verdict of one scorer on one case.

    `value` is in [0, 1]. `passed` is the binary verdict used for pass rates.
    `reason` is a short human-readable explanation (the judge's critique, or
    which check failed) so every failure can be inspected.
    """

    scorer: str
    value: float
    passed: bool
    reason: str = ""


@dataclass
class CaseResult:
    case: Case
    output: AgentOutput
    scores: list[Score]

    def score(self, scorer: str) -> Score | None:
        return next((s for s in self.scores if s.scorer == scorer), None)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CaseResult":
        return cls(
            case=Case.from_dict(d["case"]),
            output=AgentOutput.from_dict(d["output"]),
            scores=[Score(**s) for s in d["scores"]],
        )

"""An offline stand-in for a judge model, used in tests and the no-API-key demo.

It is deliberately simple: a criterion passes if the response shares enough
words with the reference answer. It is not a substitute for a real judge;
it exists so the whole pipeline (prompts, schemas, calibration, reports) can
be run and tested without network access or cost.
"""

from __future__ import annotations

import re
from typing import Any


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - {"the", "a", "an", "to", "of", "is", "and", "you", "your", "i"}


def _section(prompt: str, tag: str) -> str:
    m = re.search(rf"<{tag}>\n?(.*?)\n?</{tag}>", prompt, re.S)
    return m.group(1) if m else ""


class KeywordJudgeLLM:
    model = "fake-keyword-judge"

    def __init__(self, threshold: float = 0.5):
        self.threshold = threshold

    def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        props = schema.get("properties", {})
        if "winner" in props:  # pairwise judge
            ref = _words(_section(prompt, "reference"))
            a = len(_words(_section(prompt, "response_a")) & ref)
            b = len(_words(_section(prompt, "response_b")) & ref)
            winner = "A" if a > b else "B" if b > a else "tie"
            return {"reasoning": f"overlap A={a} B={b}", "winner": winner}

        ref = _words(_section(prompt, "reference"))
        resp = _words(_section(prompt, "response"))
        overlap = len(ref & resp) / max(len(ref), 1) if ref else (1.0 if resp else 0.0)
        verdict = overlap >= self.threshold
        criteria = re.findall(r"^- \[(\w+)\]", _section(prompt, "criteria"), re.M)
        return {
            "criteria": [
                {"id": c, "critique": f"word overlap {overlap:.2f}", "pass": verdict} for c in criteria
            ]
        }

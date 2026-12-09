"""Claude as the judge model.

Credentials come from the environment (`ANTHROPIC_API_KEY`, or a profile from
`ant auth login`). Structured outputs (`output_config.format`) guarantee the
reply is JSON that matches the verdict schema, so no fragile parsing is needed.
"""

from __future__ import annotations

import json
from typing import Any

import anthropic


class JudgeRefused(RuntimeError):
    pass


class AnthropicJudgeLLM:
    DEFAULT_MODEL = "claude-opus-5-5"

    def __init__(self, model: str = DEFAULT_MODEL, effort: str = "medium", max_tokens: int = 16000):
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.client = anthropic.Anthropic()

    def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            # If a safety classifier declines, re-run on a fallback model in the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise JudgeRefused(f"judge model declined: {response.stop_details}")
        text = next(b.text for b in response.content if b.type == "text")
        return json.loads(text)

"""OpenAI models as the judge, for agents already built on OpenAI.

Reads `OPENAI_API_KEY` from the environment. Uses strict JSON-schema output.
"""

from __future__ import annotations

import json
from typing import Any


class OpenAIJudgeLLM:
    DEFAULT_MODEL = "gpt-4.1"

    def __init__(self, model: str = DEFAULT_MODEL):
        from openai import OpenAI

        self.model = model
        self.client = OpenAI()

    def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "verdict", "schema": schema, "strict": True},
            },
        )
        return json.loads(response.choices[0].message.content)

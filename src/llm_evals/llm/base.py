from __future__ import annotations

from typing import Any, Protocol


class JudgeLLM(Protocol):
    """The only thing a judge needs from a model: a JSON answer that matches a schema."""

    model: str

    def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]: ...


def make_llm(provider: str, model: str | None = None, **kwargs: Any) -> JudgeLLM:
    provider = provider.lower()
    if provider == "anthropic":
        from .anthropic_client import AnthropicJudgeLLM

        return AnthropicJudgeLLM(model=model or AnthropicJudgeLLM.DEFAULT_MODEL, **kwargs)
    if provider == "openai":
        from .openai_client import OpenAIJudgeLLM

        return OpenAIJudgeLLM(model=model or OpenAIJudgeLLM.DEFAULT_MODEL, **kwargs)
    if provider == "fake":
        from .fake import KeywordJudgeLLM

        return KeywordJudgeLLM(**kwargs)
    raise ValueError(f"Unknown judge provider: {provider}")

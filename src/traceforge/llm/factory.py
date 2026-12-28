"""Build the configured LLM client. Defaults to the offline scripted mock."""

from __future__ import annotations

from traceforge.config import Settings, load_settings
from traceforge.llm.base import LLMClient
from traceforge.llm.mock import ScriptedMockLLM
from traceforge.llm.openai_compat import OpenAICompatLLM


def build_llm(settings: Settings | None = None) -> LLMClient:
    settings = settings or load_settings()
    if settings.llm_backend == "openai":
        return OpenAICompatLLM(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            model=settings.openai_model,
        )
    return ScriptedMockLLM()

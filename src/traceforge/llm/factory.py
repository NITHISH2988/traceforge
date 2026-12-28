"""Build the configured LLM client. Defaults to the offline scripted mock."""

from __future__ import annotations

from urllib.parse import urlparse

from traceforge.config import Settings, load_settings
from traceforge.llm.base import LLMClient
from traceforge.llm.mock import ScriptedMockLLM
from traceforge.llm.openai_compat import OpenAICompatLLM


def validate_openai_base_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("OPENAI_BASE_URL must be an http or https URL with a host")
    if parsed.username or parsed.password:
        raise ValueError("OPENAI_BASE_URL must not embed credentials")
    return url.rstrip("/")


def build_llm(settings: Settings | None = None) -> LLMClient:
    settings = settings or load_settings()
    if settings.llm_backend == "openai":
        return OpenAICompatLLM(
            base_url=validate_openai_base_url(settings.openai_base_url),
            api_key=settings.openai_api_key,
            model=settings.openai_model,
        )
    return ScriptedMockLLM()

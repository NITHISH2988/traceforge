"""OpenAI-compatible chat client. Used when TRACEFORGE_LLM=openai."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator

import httpx

from traceforge.llm.base import LLMResult


class OpenAICompatLLM:
    provider = "openai_compat"

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout_s: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self._client = httpx.Client(timeout=timeout_s)

    def complete(self, messages: list[dict[str, str]]) -> LLMResult:
        started = time.perf_counter()
        response = self._client.post(
            f"{self.base_url}/chat/completions",
            headers=self._headers(),
            json={"model": self.model, "messages": messages, "temperature": 0},
        )
        response.raise_for_status()
        payload = response.json()
        text = payload["choices"][0]["message"]["content"] or ""
        usage = payload.get("usage") or {}
        ttft_ms = (time.perf_counter() - started) * 1000
        return LLMResult(
            text=text,
            model=self.model,
            provider=self.provider,
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            ttft_ms=ttft_ms,
        )

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        with self._client.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            headers=self._headers(),
            json={
                "model": self.model,
                "messages": messages,
                "temperature": 0,
                "stream": True,
            },
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[6:]
                if data.strip() == "[DONE]":
                    break
                payload = json.loads(data)
                delta = payload["choices"][0].get("delta") or {}
                token = delta.get("content")
                if token:
                    yield token

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

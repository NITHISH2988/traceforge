"""LLM protocol used by the demo agent."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol


@dataclass
class LLMResult:
    text: str
    model: str
    provider: str
    input_tokens: int
    output_tokens: int
    ttft_ms: float | None = None


class LLMClient(Protocol):
    model: str
    provider: str

    def complete(self, messages: list[dict[str, str]]) -> LLMResult: ...

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]: ...

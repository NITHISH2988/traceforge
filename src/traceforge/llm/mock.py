"""Deterministic scripted LLM so demos and tests run offline."""

from __future__ import annotations

import re
import time
from collections.abc import Iterator

from traceforge.llm.base import LLMResult

_STATUS = re.compile(r"\b(pending|processing|shipped|delivered|cancelled|delayed)\b", re.I)
_ORDER = re.compile(r"\bORD-\d+\b")


class ScriptedMockLLM:
    model = "scripted-mock"
    provider = "traceforge.mock"

    def complete(self, messages: list[dict[str, str]]) -> LLMResult:
        started = time.perf_counter()
        text = self._answer(messages)
        # Touch the clock so TTFT is non-zero even on a fast mock.
        time.sleep(0.002)
        ttft_ms = (time.perf_counter() - started) * 1000
        prompt = "\n".join(message["content"] for message in messages)
        return LLMResult(
            text=text,
            model=self.model,
            provider=self.provider,
            input_tokens=max(1, len(prompt.split())),
            output_tokens=max(1, len(text.split())),
            ttft_ms=ttft_ms,
        )

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        result = self.complete(messages)
        words = result.text.split(" ")
        for index, word in enumerate(words):
            yield word if index == 0 else f" {word}"

    def _answer(self, messages: list[dict[str, str]]) -> str:
        blob = "\n".join(message["content"] for message in messages)
        order_match = _ORDER.search(blob)
        order_id = order_match.group(0) if order_match else "the order"
        tool_section = _section(blob, "TOOL_RESULT")
        if "TOOL_ERROR" in blob or "status unavailable" in blob.lower():
            return f"I could not confirm the status of {order_id} because the order service failed."
        status_match = _STATUS.search(tool_section or "")
        if status_match:
            status = status_match.group(1).lower()
            if "stale=true" in tool_section or "last_known_good" in tool_section:
                return f"Order {order_id} was last known as {status}; this value may be stale."
            return f"Order {order_id} is currently {status}."
        return f"I could not confirm the status of {order_id} from the available data."


def _section(blob: str, marker: str) -> str:
    if marker not in blob:
        return ""
    return blob.split(marker, 1)[1]

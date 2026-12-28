"""Estimated token cost for a stored trace.

reports/v1 does not record a billed cost. These list prices match the dashboard
estimate: $0.15 per million input tokens and $0.60 per million output tokens.
"""

from __future__ import annotations

from typing import Any

INPUT_PER_MILLION_USD = 0.15
OUTPUT_PER_MILLION_USD = 0.60


def estimate_trace_cost(trace: dict[str, Any] | None) -> float | None:
    if not isinstance(trace, dict):
        return None
    input_tokens = 0
    output_tokens = 0
    for span in trace.get("spans") or []:
        if not isinstance(span, dict):
            continue
        attrs = span.get("attributes") or {}
        if not isinstance(attrs, dict):
            continue
        input_tokens += _as_int(attrs.get("gen_ai.usage.input_tokens"))
        output_tokens += _as_int(attrs.get("gen_ai.usage.output_tokens"))
    if input_tokens == 0 and output_tokens == 0:
        return None
    return (input_tokens * INPUT_PER_MILLION_USD + output_tokens * OUTPUT_PER_MILLION_USD) / 1_000_000


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0

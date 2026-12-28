"""Turn a stored trace into a plain-text summary.

Phase 1 uses this as the seam for a later in-browser helper model: the dashboard
shows this summary today, and a future Nano helper can rewrite it in plain English.
"""

from __future__ import annotations

from typing import Any


def summarize_trace(trace: dict[str, Any]) -> str:
    spans: list[dict[str, Any]] = [span for span in (trace.get("spans") or []) if isinstance(span, dict)]
    lines = [
        f"Trace {trace.get('trace_id')} ({trace.get('name')}) finished with status {trace.get('status')}.",
        f"Service {trace.get('service_name')} ran {len(spans)} spans in {_fmt_ms(trace.get('duration_ms'))}.",
    ]
    attrs = trace.get("attributes") or {}
    variant = attrs.get("traceforge.agent.variant")
    profile = attrs.get("traceforge.chaos.profile")
    if variant or profile:
        lines.append(
            "Context: "
            + ", ".join(
                part
                for part in [
                    f"agent variant {variant}" if variant else "",
                    f"chaos profile {profile}" if profile else "",
                ]
                if part
            )
            + "."
        )

    failed = [span for span in spans if span.get("status") == "error"]
    retried = [span for span in spans if (span.get("attributes") or {}).get("traceforge.retry.count")]
    llm_spans = [span for span in spans if span.get("kind") == "llm"]
    tool_spans = [span for span in spans if span.get("kind") == "tool"]
    retrieval_spans = [span for span in spans if span.get("kind") == "retrieval"]

    if retrieval_spans:
        lines.append(_describe_group("Retrieval", retrieval_spans))
    if tool_spans:
        lines.append(_describe_group("Tool calls", tool_spans))
    if llm_spans:
        lines.append(_describe_llm(llm_spans))

    if retried:
        for span in retried:
            count = (span.get("attributes") or {}).get("traceforge.retry.count")
            lines.append(f"Span {span.get('name')} retried {count} time(s).")
    if failed:
        lines.append("Failed spans:")
        for span in failed:
            detail = span.get("error_message") or "no error message recorded"
            lines.append(f"- {span.get('name')} ({span.get('kind')}): {detail}")
    elif trace.get("status") == "ok":
        lines.append("No span recorded an error.")

    slowest = max(spans, key=lambda span: span.get("duration_ms") or 0, default=None)
    if slowest is not None:
        lines.append(f"Slowest span was {slowest.get('name')} at {_fmt_ms(slowest.get('duration_ms'))}.")
    return "\n".join(lines)


def _describe_group(label: str, spans: list[dict[str, Any]]) -> str:
    names = ", ".join(f"{span.get('name')} [{span.get('status')}]" for span in spans)
    return f"{label}: {names}."


def _describe_llm(spans: list[dict[str, Any]]) -> str:
    parts = []
    for span in spans:
        attrs = span.get("attributes") or {}
        model = attrs.get("gen_ai.request.model", "unknown")
        ttft = attrs.get("traceforge.llm.ttft_ms")
        tokens_in = attrs.get("gen_ai.usage.input_tokens")
        tokens_out = attrs.get("gen_ai.usage.output_tokens")
        bit = f"{span.get('name')} model={model}"
        if ttft is not None:
            bit += f" ttft={ttft}ms"
        if tokens_in is not None or tokens_out is not None:
            bit += f" tokens={tokens_in or 0}/{tokens_out or 0}"
        parts.append(bit)
    return "LLM: " + "; ".join(parts) + "."


def _fmt_ms(value: Any) -> str:
    if value is None:
        return "unknown duration"
    return f"{float(value):.1f} ms"

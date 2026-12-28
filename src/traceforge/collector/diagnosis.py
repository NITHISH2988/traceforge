"""Deterministic root-cause classification for a stored trace.

This module is pure: it reads span status, events, and attributes and returns a
structured card. It does not call a model.
"""

from __future__ import annotations

from typing import Any

FAILURE_CLASSES = (
    "TOOL_TIMEOUT",
    "HTTP_5XX",
    "PARTIAL_PAYLOAD",
    "STALE_PAYLOAD",
    "DUPLICATE_DELIVERY",
    "STALE_CACHE_FALLBACK",
    "RETRY_EXHAUSTED",
    "CIRCUIT_OPEN",
    "TOOL_ERROR",
    "NONE",
)


def diagnose_trace(trace: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(trace, dict):
        return _card(
            failure_class="TOOL_ERROR",
            outcome="FAILED",
            failing_span=None,
            retry_count=0,
            root_cause="The trace payload was empty or malformed.",
        )

    spans = [span for span in (trace.get("spans") or []) if isinstance(span, dict)]
    raw_attrs = trace.get("attributes")
    attrs: dict[str, Any] = raw_attrs if isinstance(raw_attrs, dict) else {}
    profile = str(attrs.get("traceforge.chaos.profile") or "")
    variant = str(attrs.get("traceforge.agent.variant") or "")
    recovered = attrs.get("traceforge.recovery.recovered")

    tool_spans = [span for span in spans if span.get("kind") == "tool"]
    failing = _failing_span(spans)
    retry_count = _retry_count(tool_spans or spans)
    events = _events(tool_spans or spans)
    error_text = " ".join(str(span.get("error_message") or "") for span in spans if span.get("error_message")).lower()
    fallback = any(_truthy((span.get("attributes") or {}).get("traceforge.fallback.used")) for span in spans)
    stale_fallback = fallback or any(
        _truthy((span.get("attributes") or {}).get("traceforge.fallback.stale")) for span in spans
    )

    failure_class = "NONE"
    if "circuit_open" in events or "circuit breaker" in error_text:
        failure_class = "CIRCUIT_OPEN"
    elif stale_fallback:
        failure_class = "STALE_CACHE_FALLBACK"
    elif "timeout" in error_text or "timed out" in error_text or "deadline" in error_text:
        failure_class = "TOOL_TIMEOUT"
    elif "503" in error_text or "5xx" in error_text or "returned 5" in error_text:
        failure_class = "HTTP_5XX"
    elif "stale" in error_text:
        failure_class = "STALE_PAYLOAD"
    elif "duplicate" in error_text or "mismatched order" in error_text:
        failure_class = "DUPLICATE_DELIVERY"
    elif "missing status" in error_text or "partial" in error_text or "non-object" in error_text:
        failure_class = "PARTIAL_PAYLOAD"
    elif failing is not None:
        failure_class = "TOOL_ERROR"

    if failure_class == "TOOL_ERROR" and retry_count >= 1 and trace.get("status") == "error" and not recovered:
        failure_class = "RETRY_EXHAUSTED"
    if failure_class == "NONE" and retry_count > 0 and trace.get("status") == "error":
        failure_class = "RETRY_EXHAUSTED"

    outcome = _outcome(trace, recovered, failure_class, retry_count)
    root_cause = _root_cause(failure_class, failing, retry_count, profile, variant, outcome)
    return _card(
        failure_class=failure_class,
        outcome=outcome,
        failing_span=_span_brief(failing),
        retry_count=retry_count,
        root_cause=root_cause,
        profile=profile or None,
        variant=variant or None,
    )


def _card(
    *,
    failure_class: str,
    outcome: str,
    failing_span: dict[str, Any] | None,
    retry_count: int,
    root_cause: str,
    profile: str | None = None,
    variant: str | None = None,
) -> dict[str, Any]:
    return {
        "failure_class": failure_class,
        "outcome": outcome,
        "failing_span": failing_span,
        "retry_count": retry_count,
        "root_cause": root_cause,
        "chaos_profile": profile,
        "agent_variant": variant,
    }


def _failing_span(spans: list[dict[str, Any]]) -> dict[str, Any] | None:
    for span in spans:
        if span.get("status") == "error":
            return span
    for span in spans:
        attrs = span.get("attributes") or {}
        if isinstance(attrs, dict) and _truthy(attrs.get("traceforge.fallback.used")):
            return span
    return None


def _retry_count(spans: list[dict[str, Any]]) -> int:
    total = 0
    for span in spans:
        attrs = span.get("attributes") or {}
        if not isinstance(attrs, dict):
            continue
        raw = attrs.get("traceforge.retry.count")
        if raw is None:
            continue
        try:
            total = max(total, int(raw))
        except (TypeError, ValueError):
            continue
    return total


def _events(spans: list[dict[str, Any]]) -> set[str]:
    names: set[str] = set()
    for span in spans:
        for event in span.get("events") or []:
            if isinstance(event, dict) and event.get("name"):
                names.add(str(event["name"]))
    return names


def _outcome(trace: dict[str, Any], recovered: Any, failure_class: str, retry_count: int) -> str:
    if failure_class == "STALE_CACHE_FALLBACK":
        return "FAILED"
    if trace.get("status") == "error" or failure_class not in {"NONE"}:
        if recovered is True or (retry_count > 0 and trace.get("status") == "ok" and failure_class == "NONE"):
            return "RECOVERED"
        if trace.get("status") == "ok" and recovered is True:
            return "RECOVERED"
        if trace.get("status") != "ok":
            return "FAILED"
    if recovered is True:
        return "RECOVERED"
    if trace.get("status") == "ok":
        return "PASSED"
    return "FAILED"


def _root_cause(
    failure_class: str,
    failing: dict[str, Any] | None,
    retry_count: int,
    profile: str,
    variant: str,
    outcome: str,
) -> str:
    span_name = str((failing or {}).get("name") or "the tool span")
    error = str((failing or {}).get("error_message") or "").strip()
    profile_bit = f" Chaos profile {profile}." if profile else ""
    variant_bit = f" Agent variant {variant}." if variant else ""
    detail = f" {error}" if error else ""
    messages = {
        "TOOL_TIMEOUT": f"{span_name} timed out before the order service answered.{detail}",
        "HTTP_5XX": f"{span_name} received a server error from the order service.{detail}",
        "PARTIAL_PAYLOAD": f"{span_name} received a payload that was missing required order fields.{detail}",
        "STALE_PAYLOAD": f"{span_name} received a stale order payload and rejected it.{detail}",
        "DUPLICATE_DELIVERY": f"{span_name} received a duplicate or mismatched delivery.{detail}",
        "STALE_CACHE_FALLBACK": (f"{span_name} exhausted live reads and returned a labelled last-known-good fallback."),
        "RETRY_EXHAUSTED": f"{span_name} failed after {retry_count} retr{'y' if retry_count == 1 else 'ies'}.{detail}",
        "CIRCUIT_OPEN": f"The order-service circuit breaker opened and stopped further calls on {span_name}.",
        "TOOL_ERROR": f"{span_name} failed.{detail}",
        "NONE": "No failing span was recorded. The run completed without a classified tool fault.",
    }
    text = messages.get(failure_class, messages["TOOL_ERROR"])
    if outcome == "RECOVERED":
        text = f"The first tool attempt failed, then a later attempt recovered. {text}"
    return (text + profile_bit + variant_bit).strip()


def _span_brief(span: dict[str, Any] | None) -> dict[str, Any] | None:
    if span is None:
        return None
    return {
        "span_id": span.get("span_id"),
        "name": span.get("name"),
        "kind": span.get("kind"),
        "status": span.get("status"),
        "error_message": span.get("error_message"),
        "duration_ms": span.get("duration_ms"),
    }


def _truthy(value: Any) -> bool:
    return value is True or value == "true" or value == 1

"""Reference traces for an empty collector.

The three records are fixed so `traceforge seed-demo` can be run more than once.
They are labelled demo data. They are not part of the published reports/v1 eval.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from traceforge.collector.diagnosis import diagnose_trace
from traceforge.sdk.models import SpanRecord, TraceRecord

QUESTION = "What is the status of order ORD-1001?"


def demo_traces(now: float | None = None) -> list[TraceRecord]:
    started = time.time() if now is None else now
    return [
        _trace(
            trace_id="d" * 31 + "1",
            status="ok",
            profile="healthy",
            variant="resilient",
            recovered=False,
            tool_status="ok",
            tool_error=None,
            retry_count=0,
            answer="Order ORD-1001 is shipped.",
            started_at=started,
        ),
        _trace(
            trace_id="d" * 31 + "2",
            status="ok",
            profile="timeout",
            variant="resilient",
            recovered=True,
            tool_status="ok",
            tool_error=None,
            retry_count=1,
            first_attempt_error="timeout calling order service for ORD-1001",
            answer="Order ORD-1001 is shipped.",
            started_at=started + 1,
        ),
        _trace(
            trace_id="d" * 31 + "3",
            status="error",
            profile="timeout",
            variant="naive",
            recovered=False,
            tool_status="error",
            tool_error="timeout calling order service for ORD-1001",
            retry_count=0,
            answer=None,
            started_at=started + 2,
        ),
    ]


def seed_collector(collector_url: str, api_key: str = "") -> list[dict[str, Any]]:
    headers = {"X-API-Key": api_key} if api_key else {}
    posted: list[dict[str, Any]] = []
    with httpx.Client(timeout=5.0) as client:
        for trace in demo_traces():
            response = client.post(
                f"{collector_url.rstrip('/')}/v1/traces",
                json=trace.model_dump(),
                headers=headers,
            )
            response.raise_for_status()
            card = diagnose_trace(trace.model_dump())
            posted.append({"trace_id": trace.trace_id, "outcome": card["outcome"]})
    return posted


def _trace(
    *,
    trace_id: str,
    status: str,
    profile: str,
    variant: str,
    recovered: bool,
    tool_status: str,
    tool_error: str | None,
    retry_count: int,
    answer: str | None,
    started_at: float,
    first_attempt_error: str | None = None,
) -> TraceRecord:
    suffix = trace_id[-1]
    root_id = f"{suffix}root".ljust(16, "0")
    tool_id = f"{suffix}tool".ljust(16, "0")
    spans = [
        SpanRecord(
            span_id=root_id,
            trace_id=trace_id,
            parent_span_id=None,
            name="answer_order_question",
            kind="agent",
            started_at=started_at,
            ended_at=started_at + 0.2,
            duration_ms=200.0,
            status="ok" if status == "ok" else "error",
            error_message=None,
            input={"question": QUESTION},
            output={"answer": answer} if answer else None,
        ),
        SpanRecord(
            span_id=tool_id,
            trace_id=trace_id,
            parent_span_id=root_id,
            name="get_order_status",
            kind="tool",
            started_at=started_at + 0.01,
            ended_at=started_at + 0.16,
            duration_ms=150.0,
            status="ok" if tool_status == "ok" else "error",
            error_message=tool_error or first_attempt_error,
            attributes={
                "gen_ai.tool.name": "get_order_status",
                "traceforge.retry.count": retry_count,
            },
            input={"order_id": "ORD-1001"},
            output={"order_id": "ORD-1001", "status": "shipped"} if tool_status == "ok" else None,
        ),
    ]
    return TraceRecord(
        trace_id=trace_id,
        name="answer_order_question",
        service_name="order-status-agent",
        started_at=started_at,
        ended_at=started_at + 0.2,
        duration_ms=200.0,
        status="ok" if status == "ok" else "error",
        attributes={
            "traceforge.agent.variant": variant,
            "traceforge.chaos.profile": profile,
            "traceforge.chaos.seed": 42,
            "traceforge.recovery.recovered": recovered,
            "traceforge.demo.seed": True,
        },
        spans=spans,
    )

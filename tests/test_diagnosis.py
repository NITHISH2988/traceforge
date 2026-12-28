from traceforge.collector.diagnosis import diagnose_trace


def test_diagnosis_timeout_and_malformed():
    card = diagnose_trace(None)
    assert card["failure_class"] == "TOOL_ERROR"
    timeout = diagnose_trace(
        {
            "status": "error",
            "attributes": {"traceforge.chaos.profile": "timeout", "traceforge.agent.variant": "naive"},
            "spans": [
                {
                    "span_id": "s1",
                    "name": "get_order_status",
                    "kind": "tool",
                    "status": "error",
                    "error_message": "timeout calling order service for ORD-1001",
                    "attributes": {},
                    "events": [],
                }
            ],
        }
    )
    assert timeout["failure_class"] == "TOOL_TIMEOUT"
    assert timeout["outcome"] == "FAILED"
    assert timeout["failing_span"]["name"] == "get_order_status"


def test_diagnosis_fallback_circuit_and_recovery():
    fallback = diagnose_trace(
        {
            "status": "ok",
            "attributes": {},
            "spans": [
                {
                    "name": "get_order_status",
                    "kind": "tool",
                    "status": "ok",
                    "attributes": {"traceforge.fallback.used": True, "traceforge.retry.count": 4},
                    "events": [{"name": "fallback"}],
                }
            ],
        }
    )
    assert fallback["failure_class"] == "STALE_CACHE_FALLBACK"
    assert fallback["retry_count"] == 4

    circuit = diagnose_trace(
        {
            "status": "error",
            "spans": [
                {
                    "name": "get_order_status",
                    "kind": "tool",
                    "status": "error",
                    "error_message": "circuit breaker is open for the order service",
                    "events": [{"name": "circuit_open"}],
                    "attributes": {},
                }
            ],
        }
    )
    assert circuit["failure_class"] == "CIRCUIT_OPEN"

    recovered = diagnose_trace(
        {
            "status": "ok",
            "attributes": {"traceforge.recovery.recovered": True},
            "spans": [{"name": "root", "kind": "agent", "status": "ok", "attributes": {}, "events": []}],
        }
    )
    assert recovered["outcome"] == "RECOVERED"


def test_diagnosis_endpoint_does_not_change_summary(collector_client):
    from traceforge.sdk.models import SpanRecord, TraceRecord

    trace = TraceRecord(
        trace_id="c" * 32,
        name="answer_order_question",
        service_name="order-status-agent",
        started_at=1.0,
        ended_at=1.2,
        duration_ms=200.0,
        status="error",
        attributes={"traceforge.agent.variant": "naive"},
        spans=[
            SpanRecord(
                span_id="4" * 16,
                trace_id="c" * 32,
                parent_span_id=None,
                name="get_order_status",
                kind="tool",
                started_at=1.0,
                ended_at=1.2,
                duration_ms=200.0,
                status="error",
                error_message="TimeoutError: order service timed out",
            )
        ],
    )
    collector_client.post("/v1/traces", json=trace.model_dump(mode="json"))
    summary = collector_client.get(f"/v1/traces/{trace.trace_id}/summary").json()
    assert set(summary) == {"trace_id", "summary"}
    diagnosis = collector_client.get(f"/v1/traces/{trace.trace_id}/diagnosis").json()
    assert diagnosis["failure_class"] == "TOOL_TIMEOUT"
    missing = collector_client.get("/v1/traces/missing/diagnosis")
    assert missing.status_code == 404

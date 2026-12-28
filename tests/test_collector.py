from traceforge.sdk.models import SpanRecord, TraceRecord


def _sample_trace() -> TraceRecord:
    return TraceRecord(
        trace_id="a" * 32,
        name="answer_order_question",
        service_name="order-status-agent",
        started_at=1.0,
        ended_at=1.2,
        duration_ms=200.0,
        status="error",
        attributes={"traceforge.agent.variant": "naive"},
        spans=[
            SpanRecord(
                span_id="1" * 16,
                trace_id="a" * 32,
                parent_span_id=None,
                name="answer_order_question",
                kind="agent",
                started_at=1.0,
                ended_at=1.2,
                duration_ms=200.0,
                status="error",
            ),
            SpanRecord(
                span_id="2" * 16,
                trace_id="a" * 32,
                parent_span_id="1" * 16,
                name="get_order_status",
                kind="tool",
                started_at=1.01,
                ended_at=1.15,
                duration_ms=140.0,
                status="error",
                error_message="TimeoutError: order service timed out",
            ),
        ],
    )


def test_ingest_list_tree_and_span(collector_client):
    trace = _sample_trace()
    response = collector_client.post("/v1/traces", json=trace.model_dump(mode="json"))
    assert response.status_code == 200

    listed = collector_client.get("/v1/traces").json()["traces"]
    assert listed[0]["trace_id"] == trace.trace_id

    detail = collector_client.get(f"/v1/traces/{trace.trace_id}").json()
    assert detail["tree"][0]["children"][0]["name"] == "get_order_status"

    span = collector_client.get("/v1/spans/" + "2" * 16).json()
    assert span["kind"] == "tool"
    assert span["status"] == "error"


def test_trace_summary_endpoint(collector_client):
    trace = _sample_trace()
    collector_client.post("/v1/traces", json=trace.model_dump(mode="json"))
    summary = collector_client.get(f"/v1/traces/{trace.trace_id}/summary").json()["summary"]
    assert "get_order_status" in summary
    assert "timed out" in summary


def test_eval_roundtrip(collector_client):
    payload = {
        "id": "eval123",
        "created_at": 10.0,
        "payload": {"summary": {"naive": {"correct_answer_rate": 0.2}}, "config": {}},
    }
    assert collector_client.post("/v1/evals", json=payload).status_code == 200
    latest = collector_client.get("/v1/evals/latest").json()
    assert latest["id"] == "eval123"

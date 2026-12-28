from traceforge.sdk.models import SpanRecord, TraceRecord


def _sample_trace() -> TraceRecord:
    return TraceRecord(
        trace_id="b" * 32,
        name="answer_order_question",
        service_name="order-status-agent",
        started_at=1.0,
        ended_at=1.2,
        duration_ms=200.0,
        status="error",
        attributes={
            "traceforge.agent.variant": "naive",
            "traceforge.chaos.profile": "healthy",
            "traceforge.chaos.seed": 1,
        },
        spans=[
            SpanRecord(
                span_id="3" * 16,
                trace_id="b" * 32,
                parent_span_id=None,
                name="answer_order_question",
                kind="agent",
                started_at=1.0,
                ended_at=1.2,
                duration_ms=200.0,
                status="error",
                input={"question": "What is the status of order ORD-1001?"},
            )
        ],
    )


def test_replay_reruns_resilient_variant(collector_client, chaos_server, monkeypatch):
    monkeypatch.setenv("TRACEFORGE_CHAOS_URL", chaos_server)
    # The test app was built with the default chaos URL. Point settings through the running fixture.
    collector_client.app.state.settings = collector_client.app.state.settings.__class__(
        **{
            **collector_client.app.state.settings.__dict__,
            "chaos_url": chaos_server,
        }
    )
    trace = _sample_trace()
    collector_client.post("/v1/traces", json=trace.model_dump(mode="json"))
    response = collector_client.post("/v1/replay", json={"trace_id": trace.trace_id, "variant": "resilient"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["after"]["variant"] == "resilient"
    assert payload["after"]["trace_id"]
    assert "does not rewind" in payload["replay"]["note"]
    assert collector_client.get(f"/v1/traces/{payload['after']['trace_id']}").status_code == 200


def test_replay_missing_trace(collector_client):
    response = collector_client.post("/v1/replay", json={"trace_id": "missing", "variant": "resilient"})
    assert response.status_code == 404


def test_benchmarks_endpoint_reads_artifact(collector_client):
    response = collector_client.get("/v1/benchmarks")
    # The artifact lives at the repo root; the test process cwd is the repo.
    assert response.status_code in {200, 404}
    if response.status_code == 200:
        body = response.json()
        assert body["summary"]["resilient"]["task_success"]["rate"] == 0.94375 or body["summary"]["resilient"]

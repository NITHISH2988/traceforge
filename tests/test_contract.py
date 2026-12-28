"""SDK payloads must round-trip through the collector contract."""

from traceforge.sdk.models import TraceRecord
from traceforge.sdk.tracer import Tracer


def test_sdk_trace_round_trips_through_collector(collector_client):
    exporter_traces = []

    class Capture:
        def export(self, trace: TraceRecord) -> None:
            exporter_traces.append(trace)

        def shutdown(self) -> None:
            return None

        def dropped(self) -> int:
            return 0

    tracer = Tracer(service_name="contract", exporter=Capture())
    with tracer.start_trace("answer_order_question", kind="agent") as root:
        root.set_input({"question": "status?"})
        with tracer.span("get_order_status", kind="tool") as span:
            span.set_output({"status": "shipped"})

    payload = exporter_traces[0].model_dump(mode="json")
    accepted = collector_client.post("/v1/traces", json=payload)
    assert accepted.status_code == 200

    listed = collector_client.get("/v1/traces").json()
    assert listed["total"] >= 1
    detail = collector_client.get(f"/v1/traces/{payload['trace_id']}").json()
    assert detail["tree"][0]["children"][0]["name"] == "get_order_status"
    span_id = detail["spans"][1]["span_id"]
    span = collector_client.get(f"/v1/spans/{span_id}").json()
    assert span["kind"] == "tool"


def test_collector_rejects_unbounded_trace(collector_client):
    response = collector_client.post(
        "/v1/traces",
        json={
            "trace_id": "a" * 80,
            "name": "too-long",
            "service_name": "contract",
            "started_at": 1.0,
            "spans": [],
        },
    )
    assert response.status_code == 422

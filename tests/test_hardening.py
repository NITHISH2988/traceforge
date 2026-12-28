from __future__ import annotations

import time

from fastapi.testclient import TestClient

from traceforge.agent.cache import LastKnownGoodCache
from traceforge.agent.circuit import CircuitBreaker, CircuitOpenError
from traceforge.collector.app import create_app
from traceforge.collector.store import Store
from traceforge.config import Settings
from traceforge.sdk.context import bind_context
from traceforge.sdk.exporter import BatchingExporter, CompositeExporter, HttpExporter, InMemoryExporter
from traceforge.sdk.models import SpanRecord, TraceRecord
from traceforge.sdk.otlp import OtlpExporter
from traceforge.sdk.tracer import Tracer, current_span


def _settings(tmp_path, api_key: str = "") -> Settings:
    return Settings(
        collector_host="127.0.0.1",
        collector_port=8080,
        chaos_host="127.0.0.1",
        chaos_port=8090,
        database_url=f"sqlite:///{tmp_path / 'hard.db'}",
        collector_url="http://127.0.0.1:8080",
        chaos_url="http://127.0.0.1:8090",
        llm_backend="mock",
        openai_base_url="http://localhost",
        openai_api_key="",
        openai_model="mock",
        data_dir=tmp_path,
        dashboard_dir=tmp_path / "missing",
        api_key=api_key,
        retention_hours=0,
        otlp_endpoint="",
    )


def test_circuit_opens_and_half_opens():
    breaker = CircuitBreaker(failure_threshold=2, reset_timeout_s=0.01)
    breaker.record_failure()
    breaker.record_failure()
    try:
        breaker.before_call()
        raise AssertionError("expected open circuit")
    except CircuitOpenError:
        pass
    time.sleep(0.02)
    breaker.before_call()
    assert breaker.state == "half_open"
    breaker.record_success()
    assert breaker.state == "closed"


def test_cache_labels_stale_and_expires():
    cache = LastKnownGoodCache(ttl_s=0.01)
    cache.put("ORD-1001", {"order_id": "ORD-1001", "status": "shipped"})
    item = cache.get("ORD-1001")
    assert item is not None
    assert item["stale"] is True
    assert item["status"] == "shipped"
    time.sleep(0.02)
    assert cache.get("ORD-1001") is None
    cache.clear()


def test_bind_context_preserves_span():
    exporter = InMemoryExporter()
    tracer = Tracer(exporter=exporter)
    seen = {}

    def inner() -> None:
        span = current_span()
        seen["name"] = None if span is None else span.name

    with tracer.start_trace("root", kind="agent"):
        bind_context(inner)()
    assert seen["name"] == "root"


def test_batching_exporter_drops_when_full_and_fail_opens():
    exporter = BatchingExporter("http://127.0.0.1:9", max_queue=1, batch_size=8, flush_interval_s=0.05)
    trace = TraceRecord(
        trace_id="a" * 32,
        name="t",
        service_name="s",
        started_at=1.0,
        spans=[],
    )
    for _ in range(20):
        exporter.export(trace)
    time.sleep(0.2)
    assert exporter.dropped() >= 1
    exporter.shutdown()


def test_http_exporter_fail_open():
    exporter = HttpExporter("http://127.0.0.1:9", timeout_s=0.1)
    exporter.export(TraceRecord(trace_id="b" * 32, name="t", service_name="s", started_at=1.0, spans=[]))
    assert exporter.dropped() == 1
    exporter.shutdown()


def test_otlp_exporter_fail_open():
    exporter = OtlpExporter("http://127.0.0.1:9")
    exporter.export(
        TraceRecord(
            trace_id="c" * 32,
            name="t",
            service_name="s",
            started_at=1.0,
            spans=[
                SpanRecord(
                    span_id="d" * 16,
                    trace_id="c" * 32,
                    name="chat",
                    kind="llm",
                    started_at=1.0,
                    ended_at=1.1,
                    attributes={"gen_ai.request.model": "mock"},
                )
            ],
        )
    )
    exporter.shutdown()


def test_composite_exporter():
    memory = InMemoryExporter()
    CompositeExporter([memory]).export(TraceRecord(trace_id="e" * 32, name="t", service_name="s", started_at=1.0))
    assert memory.traces


def test_collector_auth_metrics_and_ready(tmp_path):
    settings = _settings(tmp_path, api_key="secret")
    app = create_app(settings, store=Store(settings.database_url))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
        assert client.get("/metrics").status_code == 200
        denied = client.get("/v1/traces")
        assert denied.status_code == 401
        allowed = client.get("/v1/traces", headers={"X-API-Key": "secret"})
        assert allowed.status_code == 200
        assert "total" in allowed.json()

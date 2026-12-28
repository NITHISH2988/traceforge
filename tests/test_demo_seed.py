from traceforge.collector.demo_seed import demo_traces, seed_collector
from traceforge.collector.diagnosis import diagnose_trace
from traceforge.collector.store import Store


def test_demo_traces_cover_passed_recovered_and_failed() -> None:
    outcomes = {diagnose_trace(trace.model_dump())["outcome"] for trace in demo_traces()}
    assert outcomes == {"PASSED", "RECOVERED", "FAILED"}


def test_fresh_store_starts_empty(tmp_path) -> None:
    store = Store(f"sqlite:///{tmp_path / 'fresh.db'}")
    assert store.count_traces() == 0


def test_seed_demo_posts_reference_traces(collector_client) -> None:
    assert collector_client.get("/v1/traces").json()["total"] == 0
    posted = []
    for trace in demo_traces():
        response = collector_client.post("/v1/traces", json=trace.model_dump())
        assert response.status_code == 200
        posted.append(trace.trace_id)
    listed = collector_client.get("/v1/traces").json()
    assert listed["total"] == 3
    outcomes = {item["outcome"] for item in listed["traces"]}
    assert outcomes == {"PASSED", "RECOVERED", "FAILED"}
    assert {item["trace_id"] for item in listed["traces"]} == set(posted)

    # Re-seeding replaces the same ids instead of duplicating them.
    for trace in demo_traces():
        assert collector_client.post("/v1/traces", json=trace.model_dump()).status_code == 200
    assert collector_client.get("/v1/traces").json()["total"] == 3


def test_seed_collector_requires_a_live_collector() -> None:
    try:
        seed_collector("http://127.0.0.1:1")
    except Exception as exc:
        assert "127.0.0.1" in str(exc) or exc.__class__.__name__
    else:
        raise AssertionError("seed_collector should fail when the collector is down")

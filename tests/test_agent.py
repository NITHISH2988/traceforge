import httpx

from traceforge.agent.runtime import run_agent
from traceforge.eval.metrics import is_correct
from traceforge.llm.mock import ScriptedMockLLM


def test_healthy_naive_and_resilient_are_correct(chaos_server, memory_tracer):
    tracer, exporter = memory_tracer
    httpx.post(f"{chaos_server}/admin/reset", params={"profile": "healthy", "seed": 1})
    llm = ScriptedMockLLM()
    for variant in ("naive", "resilient"):
        result = run_agent(
            "What is the status of order ORD-1001?",
            variant=variant,
            tracer=tracer,
            llm=llm,
            chaos_url=chaos_server,
            chaos_profile="healthy",
            chaos_seed=1,
        )
        assert result.success
        assert is_correct(result)
        assert "shipped" in result.answer
    assert len(exporter.traces) == 2
    kinds = {span.kind for span in exporter.traces[0].spans}
    assert {"agent", "retrieval", "tool", "llm"} <= kinds


def test_resilient_recovers_from_timeouts_more_often_than_naive(chaos_server, memory_tracer):
    tracer, _exporter = memory_tracer
    llm = ScriptedMockLLM()
    naive_correct = 0
    resilient_correct = 0
    for seed in range(20, 32):
        httpx.post(f"{chaos_server}/admin/reset", params={"profile": "timeout", "seed": seed})
        naive = run_agent(
            "What is the status of order ORD-1005?",
            variant="naive",
            tracer=tracer,
            llm=llm,
            chaos_url=chaos_server,
            chaos_profile="timeout",
            chaos_seed=seed,
        )
        httpx.post(f"{chaos_server}/admin/reset", params={"profile": "timeout", "seed": seed})
        resilient = run_agent(
            "What is the status of order ORD-1005?",
            variant="resilient",
            tracer=tracer,
            llm=llm,
            chaos_url=chaos_server,
            chaos_profile="timeout",
            chaos_seed=seed,
        )
        naive_correct += int(is_correct(naive))
        resilient_correct += int(is_correct(resilient))
    assert resilient_correct > naive_correct


def test_resilient_rejects_stale_payloads(chaos_server, memory_tracer):
    tracer, _exporter = memory_tracer
    llm = ScriptedMockLLM()
    recovered = 0
    stale_seen = 0
    for seed in range(1, 25):
        httpx.post(f"{chaos_server}/admin/reset", params={"profile": "stale", "seed": seed})
        probe = httpx.get(f"{chaos_server}/orders/ORD-1001")
        httpx.post(f"{chaos_server}/admin/reset", params={"profile": "stale", "seed": seed})
        if probe.status_code == 200 and probe.json().get("order", {}).get("stale"):
            stale_seen += 1
            result = run_agent(
                "What is the status of order ORD-1001?",
                variant="resilient",
                tracer=tracer,
                llm=llm,
                chaos_url=chaos_server,
                chaos_profile="stale",
                chaos_seed=seed,
            )
            if is_correct(result):
                recovered += 1
    assert stale_seen > 0
    assert recovered > 0

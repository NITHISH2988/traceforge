from traceforge.collector.summary import summarize_trace


def test_summary_handles_empty_and_malformed_spans():
    text = summarize_trace({"trace_id": "t0", "name": "empty", "status": "ok", "spans": [None, "bad"]})
    assert "Trace t0" in text
    assert "unknown duration" in summarize_trace({"trace_id": "t1", "spans": []})


def test_summary_covers_retrieval_tools_llm_retries_and_failures():
    trace = {
        "trace_id": "t2",
        "name": "answer_order_question",
        "service_name": "order-status-agent",
        "status": "error",
        "duration_ms": 42.25,
        "attributes": {
            "traceforge.agent.variant": "naive",
            "traceforge.chaos.profile": "timeout",
        },
        "spans": [
            {"name": "retrieve_policy", "kind": "retrieval", "status": "ok"},
            {
                "name": "get_order_status",
                "kind": "tool",
                "status": "error",
                "error_message": "timeout calling order service",
                "attributes": {"traceforge.retry.count": 2},
                "duration_ms": 30,
            },
            {
                "name": "chat.completions",
                "kind": "llm",
                "status": "ok",
                "duration_ms": 8,
                "attributes": {
                    "gen_ai.request.model": "scripted-mock",
                    "traceforge.llm.ttft_ms": 1.5,
                    "gen_ai.usage.input_tokens": 12,
                    "gen_ai.usage.output_tokens": 4,
                },
            },
            {
                "name": "chat.partial",
                "kind": "llm",
                "status": "ok",
                "attributes": {"gen_ai.usage.input_tokens": 3},
            },
        ],
    }
    text = summarize_trace(trace)
    assert "agent variant naive" in text
    assert "chaos profile timeout" in text
    assert "Retrieval:" in text
    assert "Tool calls:" in text
    assert "LLM:" in text
    assert "ttft=1.5ms" in text
    assert "tokens=12/4" in text
    assert "tokens=3/0" in text
    assert "retried 2 time(s)" in text
    assert "Failed spans:" in text
    assert "timeout calling order service" in text
    assert "Slowest span was get_order_status" in text


def test_summary_ok_trace_without_errors():
    text = summarize_trace(
        {
            "trace_id": "t3",
            "name": "ok",
            "status": "ok",
            "duration_ms": 5,
            "spans": [{"name": "root", "kind": "agent", "status": "ok", "duration_ms": 5}],
        }
    )
    assert "No span recorded an error." in text

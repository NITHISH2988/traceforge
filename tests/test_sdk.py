from traceforge.sdk.redact import default_redactor


def test_parent_child_spans_and_export(memory_tracer):
    tracer, exporter = memory_tracer
    with tracer.start_trace("root", kind="agent") as root:
        root.set_input({"question": "status?"})
        with tracer.span("retrieve_policy", kind="retrieval") as child:
            child.set_output([{"id": "policy-status"}])
        with tracer.span("chat.completions", kind="llm") as llm:
            llm.mark_first_token()
            llm.set_tokens(input_tokens=12, output_tokens=8)
            llm.set_output({"text": "Order ORD-1001 is currently shipped."})

    assert len(exporter.traces) == 1
    trace = exporter.traces[0]
    assert trace.status == "ok"
    assert len(trace.spans) == 3
    root_span = next(span for span in trace.spans if span.parent_span_id is None)
    children = [span for span in trace.spans if span.parent_span_id == root_span.span_id]
    assert {span.kind for span in children} == {"retrieval", "llm"}
    llm_span = next(span for span in trace.spans if span.kind == "llm")
    assert llm_span.attributes["gen_ai.operation.name"] == "chat"
    assert llm_span.attributes["gen_ai.usage.input_tokens"] == 12
    assert "traceforge.llm.ttft_ms" in llm_span.attributes


def test_caught_child_error_marks_trace_failed(memory_tracer):
    tracer, exporter = memory_tracer
    with tracer.start_trace("root", kind="agent"):
        try:
            with tracer.span("get_order_status", kind="tool"):
                raise TimeoutError("order service timed out")
        except TimeoutError:
            pass
    assert exporter.traces[0].status == "error"


def test_error_and_retry_are_recorded(memory_tracer):
    tracer, exporter = memory_tracer
    try:
        with (
            tracer.start_trace("failing", kind="agent"),
            tracer.span("get_order_status", kind="tool") as span,
        ):
            span.record_retry(1, "timeout")
            raise TimeoutError("order service timed out")
    except TimeoutError:
        pass

    trace = exporter.traces[0]
    assert trace.status == "error"
    tool = next(span for span in trace.spans if span.kind == "tool")
    assert tool.status == "error"
    assert tool.attributes["traceforge.retry.count"] == 1
    assert tool.events[0].name == "retry"


def test_redactor_strips_secrets_and_emails():
    payload = {
        "authorization": "Bearer abc.def",
        "user": "nithish@example.com",
        "nested": {"api_key": "sk-live", "note": "ok"},
    }
    redacted = default_redactor(payload)
    assert redacted["authorization"] == "[redacted]"
    assert redacted["user"] == "[redacted-email]"
    assert redacted["nested"]["api_key"] == "[redacted]"
    assert redacted["nested"]["note"] == "ok"
    pii = default_redactor(
        {
            "phone": "415-555-0100",
            "card": "4111 1111 1111 1111",
            "jwt": "eyJhbGciOiJIUzI1NiJ9.aaa.bbb",
        }
    )
    assert pii["phone"] == "[redacted-phone]"
    assert "[redacted-card]" in pii["card"]
    assert pii["jwt"] == "[redacted-jwt]"


def test_decorator_records_io(memory_tracer):
    tracer, exporter = memory_tracer

    @tracer.traced(kind="tool", name="lookup")
    def lookup(order_id: str) -> dict[str, str]:
        return {"order_id": order_id, "status": "shipped"}

    lookup("ORD-1001")
    trace = exporter.traces[0]
    span = trace.spans[0]
    assert span.name == "lookup"
    assert span.output["status"] == "shipped"

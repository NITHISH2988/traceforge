"""OTLP/HTTP export of TraceForge spans using the OpenTelemetry SDK."""

from __future__ import annotations

from typing import Any

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, Status, StatusCode

from traceforge.sdk.models import TraceRecord

_KIND = {
    "agent": SpanKind.INTERNAL,
    "llm": SpanKind.CLIENT,
    "tool": SpanKind.CLIENT,
    "retrieval": SpanKind.CLIENT,
    "internal": SpanKind.INTERNAL,
}


class OtlpExporter:
    def __init__(self, endpoint: str, service_name: str = "traceforge") -> None:
        self._dropped = 0
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces")
        provider.add_span_processor(BatchSpanProcessor(exporter))
        self._provider = provider
        self._tracer = provider.get_tracer("traceforge")

    def export(self, record: TraceRecord) -> None:
        try:
            by_id = {span.span_id: span for span in record.spans}
            contexts: dict[str, Any] = {}
            for span in record.spans:
                parent_ctx = None
                if span.parent_span_id and span.parent_span_id in contexts:
                    parent_ctx = trace.set_span_in_context(contexts[span.parent_span_id])
                otel_span = self._tracer.start_span(
                    span.name,
                    context=parent_ctx,
                    kind=_KIND.get(span.kind, SpanKind.INTERNAL),
                    start_time=int(span.started_at * 1_000_000_000),
                )
                for key, value in span.attributes.items():
                    if isinstance(value, (str, bool, int, float)):
                        otel_span.set_attribute(key, value)
                    else:
                        otel_span.set_attribute(key, str(value))
                if span.status == "error":
                    otel_span.set_status(Status(StatusCode.ERROR, span.error_message or ""))
                else:
                    otel_span.set_status(Status(StatusCode.OK))
                end_ns = int((span.ended_at or span.started_at) * 1_000_000_000)
                otel_span.end(end_time=end_ns)
                contexts[span.span_id] = otel_span
            _ = by_id
        except Exception:
            self._dropped += 1

    def shutdown(self) -> None:
        self._provider.shutdown()

    def dropped(self) -> int:
        return self._dropped

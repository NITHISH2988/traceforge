"""Tracing SDK: nested spans, retries, TTFT, redaction, and export."""

from __future__ import annotations

import contextlib
import functools
import os
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, ParamSpec, TypeVar

from traceforge.sdk import semconv
from traceforge.sdk.exporter import BatchingExporter, CompositeExporter, Exporter, InMemoryExporter
from traceforge.sdk.ids import new_span_id, new_trace_id
from traceforge.sdk.models import SpanEvent, SpanKind, SpanRecord, SpanStatus, TraceRecord
from traceforge.sdk.redact import Redactor, default_redactor

P = ParamSpec("P")
R = TypeVar("R")

_current_tracer: ContextVar[Tracer | None] = ContextVar("tf_tracer", default=None)
_current_span: ContextVar[Span | None] = ContextVar("tf_span", default=None)
_current_trace: ContextVar[TraceState | None] = ContextVar("tf_trace", default=None)


class TraceState:
    def __init__(
        self,
        trace_id: str,
        name: str,
        service_name: str,
        attributes: dict[str, Any] | None = None,
    ) -> None:
        self.trace_id = trace_id
        self.name = name
        self.service_name = service_name
        self.started_at = time.time()
        self.ended_at: float | None = None
        self.status: SpanStatus = "unset"
        self.attributes = attributes or {}
        self.spans: list[Span] = []

    def to_record(self) -> TraceRecord:
        ended = self.ended_at or time.time()
        duration_ms = (ended - self.started_at) * 1000
        status: SpanStatus = self.status
        if status == "unset":
            status = "error" if any(span.status == "error" for span in self.spans) else "ok"
        return TraceRecord(
            trace_id=self.trace_id,
            name=self.name,
            service_name=self.service_name,
            started_at=self.started_at,
            ended_at=ended,
            duration_ms=duration_ms,
            status=status,
            attributes=self.attributes,
            spans=[span.to_record() for span in self.spans],
        )


class Span:
    def __init__(
        self,
        *,
        span_id: str,
        trace_id: str,
        parent_span_id: str | None,
        name: str,
        kind: SpanKind,
        redactor: Redactor,
    ) -> None:
        self.span_id = span_id
        self.trace_id = trace_id
        self.parent_span_id = parent_span_id
        self.name = name
        self.kind = kind
        self.started_at = time.time()
        self.ended_at: float | None = None
        self.status: SpanStatus = "unset"
        self.error_message: str | None = None
        self.attributes: dict[str, Any] = {semconv.TF_SPAN_KIND: kind}
        self.events: list[SpanEvent] = []
        self.input: Any = None
        self.output: Any = None
        self._redactor = redactor
        self._retry_count = 0
        self._first_token_at: float | None = None

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def set_attributes(self, values: Mapping[str, Any]) -> None:
        self.attributes.update(values)

    def set_input(self, value: Any) -> None:
        self.input = self._redactor(value)

    def set_output(self, value: Any) -> None:
        self.output = self._redactor(value)

    def add_event(self, name: str, attributes: Mapping[str, Any] | None = None) -> None:
        self.events.append(SpanEvent(name=name, timestamp=time.time(), attributes=dict(attributes or {})))

    def record_retry(self, attempt: int, error: str | None = None) -> None:
        self._retry_count += 1
        self.attributes[semconv.TF_RETRY_COUNT] = self._retry_count
        self.attributes[semconv.TF_RETRY_ATTEMPT] = attempt
        payload: dict[str, Any] = {"attempt": attempt}
        if error:
            payload["error"] = error
        self.add_event("retry", payload)

    def mark_first_token(self) -> None:
        if self._first_token_at is None:
            self._first_token_at = time.time()
            ttft_ms = (self._first_token_at - self.started_at) * 1000
            self.attributes[semconv.TF_TTFT_MS] = round(ttft_ms, 3)
            self.add_event("first_token", {semconv.TF_TTFT_MS: round(ttft_ms, 3)})

    def set_tokens(self, *, input_tokens: int | None = None, output_tokens: int | None = None) -> None:
        if input_tokens is not None:
            self.attributes[semconv.GEN_AI_USAGE_INPUT_TOKENS] = input_tokens
        if output_tokens is not None:
            self.attributes[semconv.GEN_AI_USAGE_OUTPUT_TOKENS] = output_tokens

    def record_error(self, error: BaseException | str) -> None:
        self.status = "error"
        if isinstance(error, BaseException):
            self.error_message = f"{type(error).__name__}: {error}"
            self.attributes[semconv.ERROR_TYPE] = type(error).__name__
        else:
            self.error_message = error
            self.attributes[semconv.ERROR_TYPE] = "error"
        self.add_event("error", {"message": self.error_message})

    def end(self, status: SpanStatus | None = None) -> None:
        if self.ended_at is not None:
            return
        self.ended_at = time.time()
        if status is not None:
            self.status = status
        elif self.status == "unset":
            self.status = "ok"

    def to_record(self) -> SpanRecord:
        ended = self.ended_at or time.time()
        return SpanRecord(
            span_id=self.span_id,
            trace_id=self.trace_id,
            parent_span_id=self.parent_span_id,
            name=self.name,
            kind=self.kind,
            started_at=self.started_at,
            ended_at=ended,
            duration_ms=(ended - self.started_at) * 1000,
            status=self.status if self.status != "unset" else "ok",
            error_message=self.error_message,
            attributes=self.attributes,
            events=self.events,
            input=self.input,
            output=self.output,
        )


class Tracer:
    """Create traces and nested spans, then export them when the root span ends."""

    def __init__(
        self,
        *,
        service_name: str = "traceforge",
        collector_url: str | None = None,
        exporter: Exporter | None = None,
        redactor: Redactor | None = None,
    ) -> None:
        self.service_name = service_name
        self.redactor = redactor or default_redactor
        if exporter is not None:
            self.exporter = exporter
        elif collector_url:
            exporters: list[Exporter] = [BatchingExporter(collector_url)]
            otlp_endpoint = os.environ.get("TRACEFORGE_OTLP_ENDPOINT", "")
            if otlp_endpoint:
                from traceforge.sdk.otlp import OtlpExporter

                exporters.append(OtlpExporter(otlp_endpoint, service_name=service_name))
                self.exporter = CompositeExporter(exporters)
            else:
                self.exporter = exporters[0]
        else:
            self.exporter = InMemoryExporter()

    def shutdown(self) -> None:
        flush = getattr(self.exporter, "flush", None)
        if callable(flush):
            flush()
        self.exporter.shutdown()

    @contextmanager
    def start_trace(
        self,
        name: str,
        *,
        kind: SpanKind = "agent",
        attributes: Mapping[str, Any] | None = None,
    ) -> Iterator[Span]:
        trace = TraceState(
            trace_id=new_trace_id(),
            name=name,
            service_name=self.service_name,
            attributes=dict(attributes or {}),
        )
        token_trace = _current_trace.set(trace)
        token_tracer = _current_tracer.set(self)
        try:
            with self.span(name, kind=kind, attributes=attributes) as root:
                yield root
            if root.status == "error" or any(span.status == "error" for span in trace.spans):
                trace.status = "error"
            else:
                trace.status = "ok"
        except Exception:
            trace.status = "error"
            raise
        finally:
            trace.ended_at = time.time()
            with contextlib.suppress(Exception):
                self.exporter.export(trace.to_record())
            _current_trace.reset(token_trace)
            _current_tracer.reset(token_tracer)

    @contextmanager
    def span(
        self,
        name: str,
        *,
        kind: SpanKind = "internal",
        attributes: Mapping[str, Any] | None = None,
    ) -> Iterator[Span]:
        trace = _current_trace.get()
        if trace is None:
            with self.start_trace(name, kind=kind, attributes=attributes) as root:
                yield root
            return

        parent = _current_span.get()
        span = Span(
            span_id=new_span_id(),
            trace_id=trace.trace_id,
            parent_span_id=parent.span_id if parent else None,
            name=name,
            kind=kind,
            redactor=self.redactor,
        )
        if attributes:
            span.set_attributes(attributes)
        if kind == "llm":
            span.set_attribute(semconv.GEN_AI_OPERATION_NAME, "chat")
        elif kind == "tool":
            span.set_attribute(semconv.GEN_AI_OPERATION_NAME, "execute_tool")
            span.set_attribute(semconv.GEN_AI_TOOL_NAME, name)
            span.set_attribute(semconv.GEN_AI_TOOL_TYPE, "function")
        elif kind == "retrieval":
            span.set_attribute(semconv.GEN_AI_OPERATION_NAME, "retrieval")
        elif kind == "agent":
            span.set_attribute(semconv.GEN_AI_OPERATION_NAME, "invoke_agent")

        trace.spans.append(span)
        token = _current_span.set(span)
        try:
            yield span
            span.end()
        except Exception as exc:
            span.record_error(exc)
            span.end("error")
            raise
        finally:
            _current_span.reset(token)

    def traced(
        self,
        name: str | None = None,
        *,
        kind: SpanKind = "internal",
    ) -> Callable[[Callable[P, R]], Callable[P, R]]:
        def decorator(fn: Callable[P, R]) -> Callable[P, R]:
            span_name = name or fn.__name__

            @functools.wraps(fn)
            def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
                with self.span(span_name, kind=kind) as span:
                    span.set_input({"args": list(args), "kwargs": dict(kwargs)})
                    result = fn(*args, **kwargs)
                    span.set_output(result)
                    return result

            return wrapper

        return decorator


def current_span() -> Span | None:
    return _current_span.get()


def current_tracer() -> Tracer | None:
    return _current_tracer.get()

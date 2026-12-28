"""Serializable span and trace records shared by the SDK and collector."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SpanKind = Literal["agent", "llm", "tool", "retrieval", "internal"]
SpanStatus = Literal["ok", "error", "unset"]


class SpanEvent(BaseModel):
    name: str
    timestamp: float
    attributes: dict[str, Any] = Field(default_factory=dict)


class SpanRecord(BaseModel):
    span_id: str
    trace_id: str
    parent_span_id: str | None = None
    name: str
    kind: SpanKind
    started_at: float
    ended_at: float | None = None
    duration_ms: float | None = None
    status: SpanStatus = "unset"
    error_message: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    events: list[SpanEvent] = Field(default_factory=list)
    input: Any = None
    output: Any = None


class TraceRecord(BaseModel):
    trace_id: str
    name: str
    service_name: str
    started_at: float
    ended_at: float | None = None
    duration_ms: float | None = None
    status: SpanStatus = "unset"
    attributes: dict[str, Any] = Field(default_factory=dict)
    spans: list[SpanRecord] = Field(default_factory=list)

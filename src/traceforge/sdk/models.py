"""Serializable span and trace records shared by the SDK and collector."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

SpanKind = Literal["agent", "llm", "tool", "retrieval", "internal"]
SpanStatus = Literal["ok", "error", "unset"]


class SpanEvent(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    timestamp: float
    attributes: dict[str, Any] = Field(default_factory=dict)


class SpanRecord(BaseModel):
    span_id: str = Field(min_length=1, max_length=32)
    trace_id: str = Field(min_length=1, max_length=64)
    parent_span_id: str | None = Field(default=None, max_length=32)
    name: str = Field(min_length=1, max_length=256)
    kind: SpanKind
    started_at: float
    ended_at: float | None = None
    duration_ms: float | None = None
    status: SpanStatus = "unset"
    error_message: str | None = Field(default=None, max_length=2000)
    attributes: dict[str, Any] = Field(default_factory=dict)
    events: list[SpanEvent] = Field(default_factory=list, max_length=200)
    input: Any = None
    output: Any = None


class TraceRecord(BaseModel):
    trace_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=256)
    service_name: str = Field(min_length=1, max_length=128)
    started_at: float
    ended_at: float | None = None
    duration_ms: float | None = None
    status: SpanStatus = "unset"
    attributes: dict[str, Any] = Field(default_factory=dict)
    spans: list[SpanRecord] = Field(default_factory=list, max_length=500)

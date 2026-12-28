"""Trace and eval persistence. SQLite by default, Postgres via DATABASE_URL."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import (
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    delete,
    select,
)
from sqlalchemy.engine import Engine

from traceforge.sdk.models import SpanRecord, TraceRecord

metadata = MetaData()

traces_table = Table(
    "traces",
    metadata,
    Column("trace_id", String(64), primary_key=True),
    Column("name", String(256), nullable=False),
    Column("service_name", String(128), nullable=False),
    Column("started_at", Float, nullable=False, index=True),
    Column("ended_at", Float),
    Column("duration_ms", Float),
    Column("status", String(16), nullable=False, index=True),
    Column("span_count", Integer, nullable=False, default=0),
    Column("attributes", Text, nullable=False, default="{}"),
)

spans_table = Table(
    "spans",
    metadata,
    Column("span_id", String(32), primary_key=True),
    Column("trace_id", String(64), nullable=False, index=True),
    Column("parent_span_id", String(32)),
    Column("name", String(256), nullable=False),
    Column("kind", String(32), nullable=False),
    Column("started_at", Float, nullable=False),
    Column("ended_at", Float),
    Column("duration_ms", Float),
    Column("status", String(16), nullable=False),
    Column("error_message", Text),
    Column("attributes", Text, nullable=False, default="{}"),
    Column("events", Text, nullable=False, default="[]"),
    Column("input", Text),
    Column("output", Text),
)

evals_table = Table(
    "eval_reports",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("created_at", Float, nullable=False),
    Column("payload", Text, nullable=False),
)


def make_engine(database_url: str) -> Engine:
    connect_args: dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(database_url, future=True, connect_args=connect_args)


class Store:
    def __init__(self, database_url: str) -> None:
        self.engine = make_engine(database_url)
        metadata.create_all(self.engine)

    def ingest_trace(self, trace: TraceRecord) -> None:
        with self.engine.begin() as conn:
            conn.execute(delete(spans_table).where(spans_table.c.trace_id == trace.trace_id))
            conn.execute(delete(traces_table).where(traces_table.c.trace_id == trace.trace_id))
            conn.execute(
                traces_table.insert().values(
                    trace_id=trace.trace_id,
                    name=trace.name,
                    service_name=trace.service_name,
                    started_at=trace.started_at,
                    ended_at=trace.ended_at,
                    duration_ms=trace.duration_ms,
                    status=trace.status,
                    span_count=len(trace.spans),
                    attributes=json.dumps(trace.attributes),
                )
            )
            if trace.spans:
                conn.execute(
                    spans_table.insert(),
                    [
                        {
                            "span_id": span.span_id,
                            "trace_id": span.trace_id,
                            "parent_span_id": span.parent_span_id,
                            "name": span.name,
                            "kind": span.kind,
                            "started_at": span.started_at,
                            "ended_at": span.ended_at,
                            "duration_ms": span.duration_ms,
                            "status": span.status,
                            "error_message": span.error_message,
                            "attributes": json.dumps(span.attributes),
                            "events": json.dumps([event.model_dump() for event in span.events]),
                            "input": json.dumps(span.input) if span.input is not None else None,
                            "output": json.dumps(span.output) if span.output is not None else None,
                        }
                        for span in trace.spans
                    ],
                )

    def count_traces(self) -> int:
        from sqlalchemy import func

        with self.engine.connect() as conn:
            value = conn.execute(select(func.count()).select_from(traces_table)).scalar_one()
        return int(value)

    def apply_retention(self, older_than: float) -> int:
        with self.engine.begin() as conn:
            old = conn.execute(select(traces_table.c.trace_id).where(traces_table.c.started_at < older_than)).all()
            ids = [row[0] for row in old]
            if not ids:
                return 0
            conn.execute(delete(spans_table).where(spans_table.c.trace_id.in_(ids)))
            conn.execute(delete(traces_table).where(traces_table.c.trace_id.in_(ids)))
        return len(ids)

    def list_traces(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        stmt = select(traces_table).order_by(traces_table.c.started_at.desc()).limit(limit).offset(offset)
        with self.engine.connect() as conn:
            rows = conn.execute(stmt).mappings().all()
        return [self._trace_summary(row) for row in rows]

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            trace_row = conn.execute(select(traces_table).where(traces_table.c.trace_id == trace_id)).mappings().first()
            if trace_row is None:
                return None
            span_rows = (
                conn.execute(
                    select(spans_table)
                    .where(spans_table.c.trace_id == trace_id)
                    .order_by(spans_table.c.started_at.asc())
                )
                .mappings()
                .all()
            )
        spans = [self._span_dict(row) for row in span_rows]
        payload = self._trace_summary(trace_row)
        payload["spans"] = spans
        payload["tree"] = build_span_tree(spans)
        return payload

    def get_span(self, span_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(spans_table).where(spans_table.c.span_id == span_id)).mappings().first()
        return None if row is None else self._span_dict(row)

    def save_eval(self, report_id: str, created_at: float, payload: dict[str, Any]) -> None:
        with self.engine.begin() as conn:
            conn.execute(delete(evals_table).where(evals_table.c.id == report_id))
            conn.execute(
                evals_table.insert().values(
                    id=report_id,
                    created_at=created_at,
                    payload=json.dumps(payload),
                )
            )

    def list_evals(self, *, limit: int = 20) -> list[dict[str, Any]]:
        stmt = select(evals_table).order_by(evals_table.c.created_at.desc()).limit(limit)
        with self.engine.connect() as conn:
            rows = conn.execute(stmt).mappings().all()
        reports = []
        for row in rows:
            payload = json.loads(row["payload"])
            reports.append(
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "summary": payload.get("summary", {}),
                }
            )
        return reports

    def get_eval(self, report_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(evals_table).where(evals_table.c.id == report_id)).mappings().first()
        if row is None:
            return None
        payload = json.loads(row["payload"])
        if not isinstance(payload, dict):
            return None
        payload["id"] = row["id"]
        payload["created_at"] = row["created_at"]
        return payload

    def latest_eval(self) -> dict[str, Any] | None:
        reports = self.list_evals(limit=1)
        if not reports:
            return None
        return self.get_eval(reports[0]["id"])

    @staticmethod
    def _trace_summary(row: Any) -> dict[str, Any]:
        return {
            "trace_id": row["trace_id"],
            "name": row["name"],
            "service_name": row["service_name"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "duration_ms": row["duration_ms"],
            "status": row["status"],
            "span_count": row["span_count"],
            "attributes": json.loads(row["attributes"] or "{}"),
        }

    @staticmethod
    def _span_dict(row: Any) -> dict[str, Any]:
        return {
            "span_id": row["span_id"],
            "trace_id": row["trace_id"],
            "parent_span_id": row["parent_span_id"],
            "name": row["name"],
            "kind": row["kind"],
            "started_at": row["started_at"],
            "ended_at": row["ended_at"],
            "duration_ms": row["duration_ms"],
            "status": row["status"],
            "error_message": row["error_message"],
            "attributes": json.loads(row["attributes"] or "{}"),
            "events": json.loads(row["events"] or "[]"),
            "input": json.loads(row["input"]) if row["input"] else None,
            "output": json.loads(row["output"]) if row["output"] else None,
        }


def build_span_tree(spans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {span["span_id"]: {**span, "children": []} for span in spans}
    roots: list[dict[str, Any]] = []
    for span in by_id.values():
        parent_id = span["parent_span_id"]
        if parent_id and parent_id in by_id:
            by_id[parent_id]["children"].append(span)
        else:
            roots.append(span)
    return roots


def span_record_from_dict(payload: dict[str, Any]) -> SpanRecord:
    return SpanRecord.model_validate(payload)

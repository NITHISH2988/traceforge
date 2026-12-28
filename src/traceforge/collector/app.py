"""Collector, query API, and dashboard host."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from traceforge.collector.store import Store
from traceforge.collector.summary import summarize_trace
from traceforge.config import Settings, load_settings
from traceforge.sdk.models import TraceRecord

logger = logging.getLogger("traceforge.collector")

INGEST_TOTAL = Counter("traceforge_ingest_total", "Traces accepted by the collector")
INGEST_REJECTED = Counter("traceforge_ingest_rejected_total", "Traces rejected by the collector")
QUERY_TOTAL = Counter("traceforge_query_total", "Collector query requests")
INGEST_LATENCY = Histogram("traceforge_ingest_latency_seconds", "Trace ingest latency")

MAX_BODY_BYTES = 1_000_000
MAX_SPANS = 500


class EvalIngest(BaseModel):
    id: str
    created_at: float
    payload: dict[str, Any]


class TracePage(BaseModel):
    traces: list[dict[str, Any]]
    total: int
    limit: int
    offset: int
    next_offset: int | None = Field(default=None)


def create_app(settings: Settings | None = None, store: Store | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    store = store or Store(settings.database_url)

    app = FastAPI(
        title="TraceForge Collector",
        version="0.2.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.store = store
    app.state.settings = settings

    @app.middleware("http")
    async def limit_and_log(request: Request, call_next):  # type: ignore[no-untyped-def]
        started = time.perf_counter()
        length = request.headers.get("content-length")
        if length and int(length) > MAX_BODY_BYTES:
            INGEST_REJECTED.inc()
            return JSONResponse({"detail": "payload too large"}, status_code=413)
        response = await call_next(request)
        logger.info(
            json.dumps(
                {
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                }
            )
        )
        return response

    def require_key(x_api_key: str | None) -> None:
        expected = settings.api_key
        if expected and x_api_key != expected:
            raise HTTPException(status_code=401, detail="invalid api key")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        store.count_traces()
        return {"status": "ready"}

    @app.get("/metrics")
    def metrics() -> PlainTextResponse:
        return PlainTextResponse(generate_latest().decode("utf-8"), media_type=CONTENT_TYPE_LATEST)

    @app.post("/v1/traces")
    def ingest_trace(trace: TraceRecord, x_api_key: str | None = Header(default=None)) -> dict[str, str]:
        require_key(x_api_key)
        if len(trace.spans) > MAX_SPANS:
            INGEST_REJECTED.inc()
            raise HTTPException(status_code=413, detail="too many spans")
        with INGEST_LATENCY.time():
            store.ingest_trace(trace)
        if settings.retention_hours > 0:
            store.apply_retention(time.time() - settings.retention_hours * 3600)
        INGEST_TOTAL.inc()
        return {"trace_id": trace.trace_id, "status": "accepted"}

    @app.get("/v1/traces")
    def list_traces(
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        x_api_key: str | None = Header(default=None),
    ) -> dict[str, Any]:
        require_key(x_api_key)
        QUERY_TOTAL.inc()
        traces = store.list_traces(limit=limit, offset=offset)
        total = store.count_traces()
        next_offset = offset + limit if offset + limit < total else None
        return {"traces": traces, "total": total, "limit": limit, "offset": offset, "next_offset": next_offset}

    @app.get("/v1/traces/{trace_id}")
    def get_trace(trace_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        require_key(x_api_key)
        QUERY_TOTAL.inc()
        trace = store.get_trace(trace_id)
        if trace is None:
            raise HTTPException(status_code=404, detail="trace not found")
        return trace

    @app.get("/v1/traces/{trace_id}/summary")
    def trace_summary(trace_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, str]:
        require_key(x_api_key)
        trace = store.get_trace(trace_id)
        if trace is None:
            raise HTTPException(status_code=404, detail="trace not found")
        return {"trace_id": trace_id, "summary": summarize_trace(trace)}

    @app.get("/v1/spans/{span_id}")
    def get_span(span_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        require_key(x_api_key)
        span = store.get_span(span_id)
        if span is None:
            raise HTTPException(status_code=404, detail="span not found")
        return span

    @app.post("/v1/evals")
    def ingest_eval(body: EvalIngest, x_api_key: str | None = Header(default=None)) -> dict[str, str]:
        require_key(x_api_key)
        store.save_eval(body.id, body.created_at, body.payload)
        return {"id": body.id, "status": "accepted"}

    @app.get("/v1/evals")
    def list_evals(x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        require_key(x_api_key)
        return {"reports": store.list_evals()}

    @app.get("/v1/evals/latest")
    def latest_eval(x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        require_key(x_api_key)
        report = store.latest_eval()
        if report is None:
            raise HTTPException(status_code=404, detail="no eval reports")
        return report

    @app.get("/v1/evals/{report_id}")
    def get_eval(report_id: str, x_api_key: str | None = Header(default=None)) -> dict[str, Any]:
        require_key(x_api_key)
        report = store.get_eval(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail="eval report not found")
        return report

    dashboard_dir = Path(settings.dashboard_dir)
    if dashboard_dir.is_dir():
        assets = dashboard_dir / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="assets")

        @app.get("/")
        def dashboard_index() -> FileResponse:
            return FileResponse(dashboard_dir / "index.html")

        @app.get("/{path:path}")
        def dashboard_spa(path: str) -> FileResponse:
            root = dashboard_dir.resolve()
            candidate = (root / path).resolve()
            if candidate.is_file() and candidate.is_relative_to(root):
                return FileResponse(candidate)
            return FileResponse(root / "index.html")

    return app

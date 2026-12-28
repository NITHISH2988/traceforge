"""Collector, query API, and dashboard host."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from traceforge.collector.store import Store
from traceforge.collector.summary import summarize_trace
from traceforge.config import Settings, load_settings
from traceforge.sdk.models import TraceRecord


class EvalIngest(BaseModel):
    id: str
    created_at: float
    payload: dict[str, Any]


def create_app(settings: Settings | None = None, store: Store | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    store = store or Store(settings.database_url)

    app = FastAPI(title="TraceForge Collector", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.store = store
    app.state.settings = settings

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/traces")
    def ingest_trace(trace: TraceRecord) -> dict[str, str]:
        store.ingest_trace(trace)
        return {"trace_id": trace.trace_id, "status": "accepted"}

    @app.get("/v1/traces")
    def list_traces(
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        return {"traces": store.list_traces(limit=limit, offset=offset)}

    @app.get("/v1/traces/{trace_id}")
    def get_trace(trace_id: str) -> dict[str, Any]:
        trace = store.get_trace(trace_id)
        if trace is None:
            raise HTTPException(status_code=404, detail="trace not found")
        return trace

    @app.get("/v1/traces/{trace_id}/summary")
    def trace_summary(trace_id: str) -> dict[str, str]:
        trace = store.get_trace(trace_id)
        if trace is None:
            raise HTTPException(status_code=404, detail="trace not found")
        return {"trace_id": trace_id, "summary": summarize_trace(trace)}

    @app.get("/v1/spans/{span_id}")
    def get_span(span_id: str) -> dict[str, Any]:
        span = store.get_span(span_id)
        if span is None:
            raise HTTPException(status_code=404, detail="span not found")
        return span

    @app.post("/v1/evals")
    def ingest_eval(body: EvalIngest) -> dict[str, str]:
        store.save_eval(body.id, body.created_at, body.payload)
        return {"id": body.id, "status": "accepted"}

    @app.get("/v1/evals")
    def list_evals() -> dict[str, Any]:
        return {"reports": store.list_evals()}

    @app.get("/v1/evals/latest")
    def latest_eval() -> dict[str, Any]:
        report = store.latest_eval()
        if report is None:
            raise HTTPException(status_code=404, detail="no eval reports")
        return report

    @app.get("/v1/evals/{report_id}")
    def get_eval(report_id: str) -> dict[str, Any]:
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
            candidate = dashboard_dir / path
            if candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(dashboard_dir / "index.html")

    return app

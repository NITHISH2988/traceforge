"""Exporters that ship completed traces to a collector or keep them in memory."""

from __future__ import annotations

import logging
from typing import Protocol

import httpx

from traceforge.sdk.models import TraceRecord

logger = logging.getLogger(__name__)


class Exporter(Protocol):
    def export(self, trace: TraceRecord) -> None: ...

    def shutdown(self) -> None: ...


class InMemoryExporter:
    def __init__(self) -> None:
        self.traces: list[TraceRecord] = []

    def export(self, trace: TraceRecord) -> None:
        self.traces.append(trace)

    def shutdown(self) -> None:
        return None


class HttpExporter:
    """POST completed traces to the collector ingest endpoint."""

    def __init__(self, collector_url: str, timeout_s: float = 5.0) -> None:
        self.collector_url = collector_url.rstrip("/")
        self._client = httpx.Client(timeout=timeout_s)

    def export(self, trace: TraceRecord) -> None:
        url = f"{self.collector_url}/v1/traces"
        try:
            response = self._client.post(url, json=trace.model_dump(mode="json"))
            response.raise_for_status()
        except httpx.HTTPError:
            logger.exception("failed to export trace %s to %s", trace.trace_id, url)

    def shutdown(self) -> None:
        self._client.close()


class CompositeExporter:
    def __init__(self, exporters: list[Exporter]) -> None:
        self.exporters = exporters

    def export(self, trace: TraceRecord) -> None:
        for exporter in self.exporters:
            exporter.export(trace)

    def shutdown(self) -> None:
        for exporter in self.exporters:
            exporter.shutdown()

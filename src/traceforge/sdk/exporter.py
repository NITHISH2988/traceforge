"""Exporters that ship completed traces without blocking the host application."""

from __future__ import annotations

import atexit
import contextlib
import logging
import queue
import threading
import time
from typing import Protocol

import httpx

from traceforge.sdk.models import TraceRecord

logger = logging.getLogger(__name__)


class Exporter(Protocol):
    def export(self, trace: TraceRecord) -> None: ...

    def shutdown(self) -> None: ...

    def dropped(self) -> int: ...


class InMemoryExporter:
    def __init__(self) -> None:
        self.traces: list[TraceRecord] = []
        self._dropped = 0

    def export(self, trace: TraceRecord) -> None:
        self.traces.append(trace)

    def shutdown(self) -> None:
        return None

    def dropped(self) -> int:
        return self._dropped


class HttpExporter:
    """Synchronous exporter kept for tests and simple scripts."""

    def __init__(self, collector_url: str, timeout_s: float = 5.0, api_key: str = "") -> None:
        self.collector_url = collector_url.rstrip("/")
        self.api_key = api_key
        self._client = httpx.Client(timeout=timeout_s)
        self._dropped = 0

    def export(self, trace: TraceRecord) -> None:
        url = f"{self.collector_url}/v1/traces"
        headers = {"X-API-Key": self.api_key} if self.api_key else {}
        try:
            response = self._client.post(url, json=trace.model_dump(mode="json"), headers=headers)
            response.raise_for_status()
        except httpx.HTTPError:
            self._dropped += 1
            logger.exception("failed to export trace %s to %s", trace.trace_id, url)

    def shutdown(self) -> None:
        self._client.close()

    def dropped(self) -> int:
        return self._dropped


class BatchingExporter:
    """Bounded background exporter. Drops traces when the queue is full."""

    def __init__(
        self,
        collector_url: str,
        *,
        api_key: str = "",
        max_queue: int = 2048,
        batch_size: int = 32,
        flush_interval_s: float = 0.2,
        timeout_s: float = 2.0,
    ) -> None:
        self.collector_url = collector_url.rstrip("/")
        self.api_key = api_key
        self.batch_size = batch_size
        self.flush_interval_s = flush_interval_s
        self._queue: queue.Queue[TraceRecord | None] = queue.Queue(maxsize=max_queue)
        self._dropped = 0
        self._exported = 0
        self._stop = threading.Event()
        self._client = httpx.Client(timeout=timeout_s)
        self._thread = threading.Thread(target=self._run, name="traceforge-export", daemon=True)
        self._thread.start()
        atexit.register(self.shutdown)

    def export(self, trace: TraceRecord) -> None:
        try:
            self._queue.put_nowait(trace)
        except queue.Full:
            self._dropped += 1

    def dropped(self) -> int:
        return self._dropped

    def exported(self) -> int:
        return self._exported

    def flush(self, timeout_s: float = 2.0) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline and not self._queue.empty():
            time.sleep(0.01)

    def shutdown(self) -> None:
        if self._stop.is_set():
            return
        self._stop.set()
        with contextlib.suppress(queue.Full):
            self._queue.put_nowait(None)
        self._thread.join(timeout=2.0)
        self._client.close()

    def _run(self) -> None:
        batch: list[TraceRecord] = []
        while not self._stop.is_set() or not self._queue.empty() or batch:
            try:
                item = self._queue.get(timeout=self.flush_interval_s)
            except queue.Empty:
                self._flush(batch)
                batch = []
                if self._stop.is_set() and self._queue.empty():
                    break
                continue
            if item is None:
                self._flush(batch)
                batch = []
                if self._stop.is_set() and self._queue.empty():
                    break
                continue
            batch.append(item)
            if len(batch) >= self.batch_size:
                self._flush(batch)
                batch = []
        self._flush(batch)

    def _flush(self, batch: list[TraceRecord]) -> None:
        if not batch:
            return
        headers = {"X-API-Key": self.api_key} if self.api_key else {}
        url = f"{self.collector_url}/v1/traces"
        for trace in batch:
            try:
                response = self._client.post(url, json=trace.model_dump(mode="json"), headers=headers)
                response.raise_for_status()
                self._exported += 1
            except httpx.HTTPError:
                self._dropped += 1
                logger.warning("dropped trace %s after export failure", trace.trace_id)


class CompositeExporter:
    def __init__(self, exporters: list[Exporter]) -> None:
        self.exporters = exporters

    def export(self, trace: TraceRecord) -> None:
        for exporter in self.exporters:
            try:
                exporter.export(trace)
            except Exception:
                logger.exception("exporter failed open")

    def shutdown(self) -> None:
        for exporter in self.exporters:
            exporter.shutdown()

    def dropped(self) -> int:
        return sum(exporter.dropped() for exporter in self.exporters)

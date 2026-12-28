"""Measure per-span tracing overhead."""

from __future__ import annotations

import statistics
import time

from traceforge.sdk.exporter import InMemoryExporter
from traceforge.sdk.tracer import Tracer


def main() -> None:
    exporter = InMemoryExporter()
    tracer = Tracer(service_name="bench", exporter=exporter)
    samples: list[float] = []
    for _ in range(2000):
        started = time.perf_counter()
        with tracer.start_trace("bench", kind="agent"):
            with tracer.span("child", kind="tool"):
                pass
        samples.append((time.perf_counter() - started) * 1_000_000)
    print(
        {
            "spans_per_trace": 2,
            "iterations": len(samples),
            "median_us": round(statistics.median(samples), 1),
            "p95_us": round(sorted(samples)[int(0.95 * (len(samples) - 1))], 1),
        }
    )


if __name__ == "__main__":
    main()

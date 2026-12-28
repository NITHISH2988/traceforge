"""Export one trace over OTLP and confirm Jaeger received it."""

from __future__ import annotations

import os
import sys
import time

import httpx

from traceforge.sdk.tracer import Tracer


def main() -> int:
    jaeger = os.environ.get("JAEGER_QUERY_URL", "http://127.0.0.1:16686")
    service = "traceforge-otlp-check"
    tracer = Tracer(
        service_name=service, collector_url=os.environ.get("TRACEFORGE_COLLECTOR_URL", "http://127.0.0.1:8080")
    )
    with tracer.start_trace("otlp_check", kind="agent") as span:
        span.set_attribute("gen_ai.operation.name", "invoke_agent")
    tracer.shutdown()

    deadline = time.time() + 20
    while time.time() < deadline:
        response = httpx.get(f"{jaeger.rstrip('/')}/api/traces", params={"service": service, "limit": 5}, timeout=5.0)
        if response.status_code == 200 and response.json().get("data"):
            print(f"jaeger received traces for {service}")
            return 0
        time.sleep(1)
    print("jaeger did not receive the OTLP trace", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Run seeded chaos scenarios for naive and resilient agents."""

from __future__ import annotations

import time
import uuid
from typing import Any

import httpx

from traceforge.agent.cache import ORDER_CACHE
from traceforge.agent.runtime import Variant, run_agent
from traceforge.chaos.orders import list_order_ids
from traceforge.chaos.profiles import PROFILES
from traceforge.eval.metrics import SLA_MS, score_runs
from traceforge.llm.base import LLMClient
from traceforge.llm.factory import build_llm
from traceforge.sdk.tracer import Tracer


def run_eval(
    *,
    chaos_url: str,
    collector_url: str | None = None,
    n_per_profile: int = 100,
    seed: int = 42,
    profiles: list[str] | None = None,
    llm: LLMClient | None = None,
    tracer: Tracer | None = None,
) -> dict[str, Any]:
    profiles = profiles or list(PROFILES)
    llm = llm or build_llm()
    owns_tracer = tracer is None
    tracer = tracer or Tracer(
        service_name="order-status-agent",
        collector_url=collector_url,
    )
    order_ids = list_order_ids()
    by_profile: dict[str, dict[str, Any]] = {}
    all_results: dict[str, list[Any]] = {"naive": [], "resilient": []}

    with httpx.Client(timeout=5.0) as client:
        for profile in profiles:
            by_profile[profile] = {}
            variants: tuple[Variant, Variant] = ("naive", "resilient")
            for variant in variants:
                runs = []
                for index in range(n_per_profile):
                    scenario_seed = seed + index
                    order_id = order_ids[index % len(order_ids)]
                    _reset_chaos(client, chaos_url, profile, scenario_seed)
                    ORDER_CACHE.clear()
                    question = f"What is the status of order {order_id}?"
                    result = run_agent(
                        question,
                        variant=variant,
                        tracer=tracer,
                        llm=llm,
                        chaos_url=chaos_url,
                        chaos_profile=profile,
                        chaos_seed=scenario_seed,
                        http_client=client,
                    )
                    runs.append(result)
                    all_results[variant].append(result)
                by_profile[profile][variant] = score_runs(runs, seed=seed)

    if owns_tracer:
        tracer.shutdown()

    report_id = uuid.uuid4().hex[:12]
    created_at = time.time()
    summary = {variant: score_runs(all_results[variant], seed=seed) for variant in ("naive", "resilient")}
    report = {
        "id": report_id,
        "created_at": created_at,
        "config": {
            "artifact_version": "v1",
            "n_per_profile": n_per_profile,
            "seed": seed,
            "profiles": profiles,
            "llm": getattr(llm, "model", "unknown"),
            "sla_ms": SLA_MS,
        },
        "summary": summary,
        "by_profile": by_profile,
        "notes": (
            "Task success requires a correct ground-truth status within the SLA "
            "and no invented or stale fallback data. Recovery rate is the share of "
            "runs whose first tool attempt failed but still reached task success. "
            "The resilient agent uses a request deadline, hedged first reads, "
            "retries with backoff and jitter, a circuit breaker, payload validation, "
            "idempotency keys, and a labelled last-known-good fallback."
        ),
    }
    if collector_url:
        _publish(collector_url, report)
    return report


def _reset_chaos(client: httpx.Client, chaos_url: str, profile: str, seed: int) -> None:
    response = client.post(
        f"{chaos_url.rstrip('/')}/admin/reset",
        params={"profile": profile, "seed": seed},
    )
    response.raise_for_status()


def _publish(collector_url: str, report: dict[str, Any]) -> None:
    with httpx.Client(timeout=5.0) as client:
        response = client.post(
            f"{collector_url.rstrip('/')}/v1/evals",
            json={"id": report["id"], "created_at": report["created_at"], "payload": report},
        )
        response.raise_for_status()

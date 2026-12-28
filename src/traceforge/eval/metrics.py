"""Scoring helpers for recovery evals."""

from __future__ import annotations

from statistics import mean
from typing import Any

from traceforge.agent.runtime import AgentResult
from traceforge.chaos.orders import get_order


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * pct
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def is_correct(result: AgentResult) -> bool:
    truth = get_order(result.order_id)
    if truth is None:
        return False
    status = str(truth["status"]).lower()
    answer = result.answer.lower()
    return result.order_id.lower() in answer and status in answer and "could not confirm" not in answer


def score_runs(results: list[AgentResult]) -> dict[str, Any]:
    n = len(results)
    if n == 0:
        return {
            "n": 0,
            "task_success": 0.0,
            "correct_answer_rate": 0.0,
            "recovery_rate": 0.0,
            "p95_latency_ms": 0.0,
            "mean_latency_ms": 0.0,
            "mean_retries": 0.0,
            "first_attempt_failures": 0,
        }
    successes = sum(1 for result in results if result.success)
    correct = sum(1 for result in results if is_correct(result))
    failed_first = [result for result in results if result.first_attempt_failed]
    recovered = sum(1 for result in failed_first if is_correct(result))
    latencies = [result.latency_ms for result in results]
    return {
        "n": n,
        "task_success": successes / n,
        "correct_answer_rate": correct / n,
        "recovery_rate": (recovered / len(failed_first)) if failed_first else None,
        "p95_latency_ms": percentile(latencies, 0.95),
        "mean_latency_ms": mean(latencies),
        "mean_retries": mean(result.retries for result in results),
        "first_attempt_failures": len(failed_first),
        "correct": correct,
        "recovered": recovered,
    }

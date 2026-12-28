"""Scoring helpers for recovery evals.

Metric definitions:
- answered: the agent returned a non-empty string.
- correct_answer: the answer names the order and the ground-truth status, and
  does not say the status could not be confirmed. Stale fallback answers do
  not count as correct.
- within_sla: end-to-end latency is at most SLA_MS.
- task_success: correct_answer and within_sla and the agent did not invent a
  status. A stale last-known-good fallback is labelled stale and is not a
  task success.
- recovery_rate: among runs whose first tool attempt failed, the share that
  still achieved task_success.
"""

from __future__ import annotations

from statistics import mean
from typing import Any

from traceforge.agent.runtime import AgentResult
from traceforge.chaos.orders import get_order
from traceforge.eval.stats import bootstrap_percentile_ci, rate_block

SLA_MS = 2000.0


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
    if result.fallback_used:
        return False
    truth = get_order(result.order_id)
    if truth is None:
        return False
    status = str(truth["status"]).lower()
    answer = result.answer.lower()
    if "could not confirm" in answer or "last known" in answer or "may be stale" in answer:
        return False
    return result.order_id.lower() in answer and status in answer


def is_task_success(result: AgentResult) -> bool:
    return bool(result.answer) and is_correct(result) and result.latency_ms <= SLA_MS and not result.invented


def score_runs(results: list[AgentResult], *, seed: int = 42) -> dict[str, Any]:
    n = len(results)
    if n == 0:
        empty = rate_block(0, 0)
        return {
            "n": 0,
            "answered": empty,
            "task_success": empty,
            "correct_answer": empty,
            "recovery": empty,
            "within_sla": empty,
            "p95_latency_ms": 0.0,
            "p95_ci95": {"low": 0.0, "high": 0.0, "point": 0.0},
            "mean_latency_ms": 0.0,
            "mean_retries": 0.0,
            "first_attempt_failures": 0,
            "sla_ms": SLA_MS,
        }
    answered = sum(1 for result in results if result.answer)
    correct = sum(1 for result in results if is_correct(result))
    sla = sum(1 for result in results if result.latency_ms <= SLA_MS)
    successes = sum(1 for result in results if is_task_success(result))
    failed_first = [result for result in results if result.first_attempt_failed]
    recovered = sum(1 for result in failed_first if is_task_success(result))
    latencies = [result.latency_ms for result in results]
    p95 = bootstrap_percentile_ci(latencies, 0.95, seed=seed)
    recovery = rate_block(recovered, len(failed_first)) if failed_first else None
    return {
        "n": n,
        "answered": rate_block(answered, n),
        "task_success": rate_block(successes, n),
        "correct_answer": rate_block(correct, n),
        "recovery": recovery,
        "within_sla": rate_block(sla, n),
        "p95_latency_ms": p95["point"],
        "p95_ci95": p95,
        "mean_latency_ms": mean(latencies),
        "mean_retries": mean(result.retries for result in results),
        "first_attempt_failures": len(failed_first),
        "sla_ms": SLA_MS,
        # Flat aliases kept so older dashboard builds can still read a rate.
        "task_success_rate": successes / n,
        "correct_answer_rate": correct / n,
        "recovery_rate": None if recovery is None else recovery["rate"],
    }

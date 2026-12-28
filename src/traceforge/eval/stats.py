"""Confidence intervals for eval rates and latency percentiles."""

from __future__ import annotations

import math
import random
from typing import Any


def wilson_interval(successes: int, n: int, z: float = 1.96) -> dict[str, float]:
    if n <= 0:
        return {"low": 0.0, "high": 0.0}
    phat = successes / n
    denom = 1 + z**2 / n
    centre = phat + z**2 / (2 * n)
    margin = z * math.sqrt((phat * (1 - phat) + z**2 / (4 * n)) / n)
    return {"low": max(0.0, (centre - margin) / denom), "high": min(1.0, (centre + margin) / denom)}


def bootstrap_percentile_ci(
    values: list[float],
    pct: float,
    *,
    draws: int = 1000,
    seed: int = 42,
) -> dict[str, float]:
    if not values:
        return {"low": 0.0, "high": 0.0, "point": 0.0}
    rng = random.Random(seed)
    point = _percentile(values, pct)
    samples = []
    n = len(values)
    for _ in range(draws):
        draw = [values[rng.randrange(n)] for _ in range(n)]
        samples.append(_percentile(draw, pct))
    samples.sort()
    low = samples[int(0.025 * (draws - 1))]
    high = samples[int(0.975 * (draws - 1))]
    return {"low": low, "high": high, "point": point}


def rate_block(successes: int, n: int) -> dict[str, Any]:
    rate = (successes / n) if n else 0.0
    interval = wilson_interval(successes, n)
    return {"rate": rate, "successes": successes, "n": n, "ci95": interval}


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * pct
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight

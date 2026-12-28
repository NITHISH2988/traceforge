"""Seedable fault selection for the mock order service."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

from traceforge.chaos.profiles import FaultProfile


@dataclass(frozen=True)
class FaultDecision:
    kind: str
    delay_s: float = 0.0


def rng_for(seed: int, *parts: object) -> random.Random:
    material = ":".join([str(seed), *[str(part) for part in parts]])
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return random.Random(int(digest[:16], 16))


def choose_fault(profile: FaultProfile, seed: int, order_id: str, attempt: int) -> FaultDecision:
    rng = rng_for(seed, profile.name, order_id, attempt)
    roll = rng.random()
    cursor = 0.0
    for kind, probability in profile.fault_table():
        cursor += probability
        if roll < cursor:
            if kind == "timeout":
                return FaultDecision("timeout", delay_s=profile.timeout_hang_s)
            if kind == "slow":
                return FaultDecision("slow", delay_s=profile.slow_delay_s)
            return FaultDecision(kind)
    return FaultDecision("none")

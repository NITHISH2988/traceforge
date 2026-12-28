"""Named fault profiles for the mock order-status service."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class FaultProfile:
    name: str
    timeout: float = 0.0
    slow: float = 0.0
    http_5xx: float = 0.0
    partial: float = 0.0
    stale: float = 0.0
    duplicate: float = 0.0
    timeout_hang_s: float = 0.55
    slow_delay_s: float = 0.18
    description: str = ""
    weights: dict[str, float] = field(default_factory=dict)

    def fault_table(self) -> list[tuple[str, float]]:
        return [
            ("timeout", self.timeout),
            ("slow", self.slow),
            ("http_5xx", self.http_5xx),
            ("partial", self.partial),
            ("stale", self.stale),
            ("duplicate", self.duplicate),
        ]


PROFILES: dict[str, FaultProfile] = {
    "healthy": FaultProfile(
        name="healthy",
        description="No injected faults. Baseline latency and correctness.",
    ),
    "timeout": FaultProfile(
        name="timeout",
        timeout=0.7,
        description="The service hangs past the client timeout on most attempts.",
    ),
    "slow": FaultProfile(
        name="slow",
        slow=0.85,
        description="Responses succeed but arrive late, inflating tail latency.",
    ),
    "http_5xx": FaultProfile(
        name="http_5xx",
        http_5xx=0.65,
        description="The service returns 503 on a majority of attempts.",
    ),
    "partial": FaultProfile(
        name="partial",
        partial=0.65,
        description="Payloads omit the status field the agent needs.",
    ),
    "stale": FaultProfile(
        name="stale",
        stale=0.65,
        description="The service returns an outdated status with an old updated_at.",
    ),
    "duplicate": FaultProfile(
        name="duplicate",
        duplicate=0.65,
        description="The service re-delivers a previous payload, possibly for another order.",
    ),
    "mixed": FaultProfile(
        name="mixed",
        timeout=0.12,
        slow=0.12,
        http_5xx=0.12,
        partial=0.1,
        stale=0.1,
        duplicate=0.1,
        description="A production-like mix of timeouts, slow calls, 5xx, partial, stale, and duplicate faults.",
    ),
}


def get_profile(name: str) -> FaultProfile:
    try:
        return PROFILES[name]
    except KeyError as exc:
        known = ", ".join(PROFILES)
        raise ValueError(f"unknown fault profile {name!r}; expected one of: {known}") from exc

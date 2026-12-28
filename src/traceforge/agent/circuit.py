"""Circuit breaker for the order-status dependency.

The breaker protects the process across calls. A single request's retry budget
is independent: opening the breaker after three failures inside one lookup
would abort retries that still have time left on the request deadline.
"""

from __future__ import annotations

import time


class CircuitOpenError(RuntimeError):
    pass


class CircuitBreaker:
    def __init__(self, *, failure_threshold: int = 8, reset_timeout_s: float = 1.5) -> None:
        self.failure_threshold = failure_threshold
        self.reset_timeout_s = reset_timeout_s
        self.failures = 0
        self.state = "closed"
        self.opened_at = 0.0

    def before_call(self) -> None:
        if self.state == "open":
            if time.monotonic() - self.opened_at >= self.reset_timeout_s:
                self.state = "half_open"
            else:
                raise CircuitOpenError("circuit breaker is open for the order service")

    def record_success(self) -> None:
        self.failures = 0
        self.state = "closed"

    def record_failure(self) -> None:
        self.failures += 1
        if self.state == "half_open" or self.failures >= self.failure_threshold:
            self.state = "open"
            self.opened_at = time.monotonic()

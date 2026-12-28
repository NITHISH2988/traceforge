# ADR 0004: Resilience design for the demo agent

## Status

Accepted

## Context

The first resilient agent opened its circuit breaker after three failures inside one lookup, which cut the retry budget short. Timeout recovery landed near 50%.

## Decision

Keep the circuit breaker for process-level protection, but give each lookup its own deadline, five attempts, hedged first read, backoff with jitter, payload validation, and idempotency keys. If every fresh read fails, return a labelled last-known-good value when one exists. Never invent a status.

## Consequences

Timeout recovery depends on retries and hedging rather than fabricated answers. Stale fallbacks are visible in the answer text and do not count as task success.

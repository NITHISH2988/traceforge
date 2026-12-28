# ADR 0003: Recovery eval methodology

## Status

Accepted

## Context

A 100% "task success" rate that only checks whether the agent returned a string hides wrong answers. Eight runs per profile is too small to compare agents.

## Decision

Task success requires the ground-truth status, latency within a 2000 ms SLA, and no invented or stale fallback data. Each profile runs 100 seeded scenarios. Rates use Wilson 95% intervals. p95 latency uses a bootstrap 95% interval. Results are written to `reports/v1`.

## Consequences

The headline number can fall below 100% when the agent answers incorrectly. Comparisons are reproducible from the seed.

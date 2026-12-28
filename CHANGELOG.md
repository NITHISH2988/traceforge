# Changelog

## Unreleased

- Added deterministic trace diagnosis, estimated token cost, and counterfactual replay.
- Replaced the dashboard with a three-pane console and a local extractive copilot.
- Added `traceforge seed-demo` and changed `make demo` to load the reference traces and leave the collector running.
- A new database starts empty. Demo traces are loaded only when requested.

## 0.2.0 - 2026-12-28

- Added SDK-collector contract tests, dashboard component tests, a local OpenAI-compatible eval path, and Jaeger verification for OTLP export.
- Tightened dashboard file serving and ingest field limits.
- Redefined task success as a correct answer within the SLA with no invented or stale fallback data.
- Raised the recovery eval to 100 seeded runs per profile and added Wilson and bootstrap confidence intervals.
- Fixed resilient timeout recovery by keeping the circuit breaker from aborting a request's retry budget, adding a request deadline, and hedging slow first reads.
- Added batched fail-open SDK export, OTLP/HTTP export, collector auth, metrics, retention, and Alembic migrations.
- Converted the dashboard to TypeScript and added component and Playwright coverage.

## 0.1.0 - 2026-12-28

- Initial tracing SDK, collector, chaos simulator, demo agent, recovery eval, and dashboard.

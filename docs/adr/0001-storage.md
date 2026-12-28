# ADR 0001: SQLite by default, Postgres in compose

## Status

Accepted

## Context

The collector needs durable traces for the dashboard and eval reports. Local demos should run without extra services. Compose should still exercise a production-like database.

## Decision

Use SQLite unless `TRACEFORGE_DATABASE_URL` points at Postgres. Schema changes go through Alembic migrations that work on both engines.

## Consequences

Local `make demo` stays simple. Compose e2e covers the Postgres path.

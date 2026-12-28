# ADR 0002: Fail-open batched SDK export

## Status

Accepted

## Context

A tracing SDK sits on the host application's request path. A slow or down collector must not add latency or raise into application code.

## Decision

Completed traces enter a bounded in-memory queue. A background thread exports them. If the queue is full or the collector is down, the SDK increments a drop counter and continues. Shutdown flushes the queue.

## Consequences

The host stays available when tracing fails. Some traces can be lost under overload, which is preferable to blocking the agent.

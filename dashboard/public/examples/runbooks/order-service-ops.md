# Order-status chaos service runbook

## Scope

This runbook covers the TraceForge mock order service used by the demo agent. The service answers `GET /orders/{order_id}` and `POST /orders/{order_id}/ack`. Faults are seedable. The same `(seed, profile, order_id, attempt)` always draws the same fault.

## Healthy path

A healthy read returns `order_id`, `status`, `carrier`, `eta`, `updated_at`, and `fresh: true`. The agent should answer with the ground-truth status. A healthy run has no retries.

## Timeout

Profile `timeout` hangs past the client deadline on most attempts. The naive agent uses one 300 ms read and usually fails with `TOOL_TIMEOUT`. The resilient agent uses a 180 ms attempt timeout, a 1.6 s request deadline, a hedged first read, and up to five attempts. If every live read fails and a last-known-good cache entry exists, the agent may return a labelled stale fallback. That fallback is not a task success.

## Slow responses

Profile `slow` still returns a valid payload, but late. A slow success is not a timeout. Check span duration before classifying the run as failed.

## HTTP 5xx

Profile `http_5xx` returns 503. The naive agent treats that as a hard tool failure. The resilient agent retries with backoff and jitter and rotates the idempotency key after a completed invalid read.

## Partial payloads

Profile `partial` omits `status`. The resilient parser rejects the payload. Do not invent a status from a partial body.

## Stale payloads

Profile `stale` returns an old `updated_at` or `stale: true`. Treat the payload as unusable. A last-known-good fallback must stay labelled stale.

## Duplicate delivery

Profile `duplicate` can re-deliver another order's payload. Match `order_id` before accepting the status.

## Circuit breaker

The process-level breaker opens after repeated failures across requests. A single lookup keeps its own retry budget. `CIRCUIT_OPEN` means later calls were refused, not that the first timeout was ignored.

## Replay

Replay re-runs the same question against the chaos service with the stored profile and seed, usually under the resilient variant. It does not rewind the original process or mutate the original trace.

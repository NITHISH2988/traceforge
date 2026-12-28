# TraceForge

TraceForge records what an AI agent actually did, then scores whether it recovered when the tools around it misbehaved.

When an agent calls a tool, retrieves a document, invokes a model, and still returns the wrong answer, the useful question is which step failed. The model may have been confused. The API may have returned stale or incomplete data. A tool call may have timed out. A retry may have changed the result. TraceForge keeps that execution as a trace tree and runs the same agent against a mock service that injects those faults on purpose.

Tracing tools such as Langfuse, Phoenix, and LangSmith already cover span capture. The part this project is built around is the chaos and recovery loop: seedable unreliable APIs, a naive agent next to a resilient one, and a report that compares task success, correct answers, recovery rate, p95 latency, and retries.

## What is in this repo

- A Python tracing SDK with nested spans for agent steps, retrieval, tool calls, and LLM calls. Export is batched, bounded, and fail-open. Spans carry inputs and outputs, redaction, errors, retries, token counts, latency, and time to first token.
- A collector API under `/v1` that ingests traces, lists them with pagination, returns a trace tree, and serves per-span detail. It also exposes health, readiness, Prometheus metrics, and an OpenAPI document.
- An OTLP/HTTP export path so the same spans can go to Jaeger or another OpenTelemetry backend.
- A mock order-status service with named fault profiles: timeout, slow, 5xx, partial payload, stale data, and duplicate delivery. A separate ack endpoint proves idempotent side effects.
- A demo agent that answers order-status questions, in naive and resilient variants. The resilient path uses a request deadline, a hedged first read, retries with backoff and jitter, a circuit breaker, payload checks, idempotency keys, and a labelled last-known-good fallback. It never invents a status.
- A recovery eval with 100 seeded scenarios per profile, Wilson intervals for rates, and bootstrap intervals for p95 latency.
- A TypeScript dashboard with a trace list, waterfall, span detail, eval tables, and a helper panel.

The default LLM is a deterministic scripted mock, so the demo and tests run offline. Any OpenAI-compatible endpoint can be plugged in with environment variables.

Span attributes follow OpenTelemetry GenAI semantic conventions where they apply, including `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, and `gen_ai.tool.name`.

## Architecture

```mermaid
flowchart LR
  subgraph agent["Demo agent"]
    Q[Order question] --> R[Retrieval]
    R --> T[Order tool]
    T --> L[LLM]
  end

  SDK[Tracing SDK] --> COL[Collector API]
  SDK --> OTLP[OTLP / Jaeger]
  agent --> SDK
  T --> CHAOS[Chaos order service]
  COL --> DB[(SQLite or Postgres)]
  COL --> UI[Dashboard]
  EVAL[Recovery eval] --> CHAOS
  EVAL --> agent
  EVAL --> COL
  UI --> SUM["Trace summary seam"]
```

The collector stores traces in SQLite by default. Set `TRACEFORGE_DATABASE_URL` to a Postgres URL when you want the compose stack. Schema changes live in Alembic migrations.

`GET /v1/traces/{trace_id}/summary` turns a stored trace into plain text. The dashboard helper panel shows that summary today. A later in-browser model can rewrite the same summary without changing the collector contract.

## Quickstart

Python 3.12 and Node 22 are enough for the local path.

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
make demo
```

`make demo` builds the dashboard, starts the collector on port 8080 and the chaos service on port 8090, runs a naive and a resilient question, executes the 100-run recovery eval, and checks that the dashboard responds. The demo writes its eval output to `reports/demo/`, which is gitignored. It does not rewrite the published baseline in `reports/v1`. The dashboard metrics strip reads that published artifact.

To keep the UI up after a demo:

```bash
.venv/bin/python -m traceforge chaos --profile mixed --seed 42
.venv/bin/python -m traceforge collector
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). OpenAPI is at `/docs`. Metrics are at `/metrics`.

Ask one question:

```bash
.venv/bin/python -m traceforge ask "What is the status of order ORD-1001?" --variant resilient
```

Use a real model:

```bash
export TRACEFORGE_LLM=openai
export OPENAI_BASE_URL=https://api.openai.com/v1
export OPENAI_API_KEY=...
export OPENAI_MODEL=gpt-4o-mini
.venv/bin/python -m traceforge eval --n 2 --seed 42
```

`OPENAI_BASE_URL` must be an `http` or `https` URL. The same variables work with any OpenAI-compatible gateway. `pytest tests/test_openai_path.py` covers this path against a local mock server. The live test runs only when `OPENAI_API_KEY` is set, so CI skips it.

Set `TRACEFORGE_API_KEY` before exposing the collector beyond localhost.

Postgres, Jaeger, and both services:

```bash
docker compose up --build
```

Compose starts Jaeger with OTLP/HTTP on port 4318. The collector reaches Postgres, the chaos service, and Jaeger through published host ports, which keeps the stack usable on hosts where container-to-container bridge traffic is blocked. To confirm export from the host after the stack is up:

```bash
export TRACEFORGE_OTLP_ENDPOINT=http://127.0.0.1:4318
.venv/bin/python scripts/verify_otlp.py
```

The script writes one trace and queries Jaeger at [http://127.0.0.1:16686](http://127.0.0.1:16686) for service `traceforge-otlp-check`. CI runs the same check in the compose job.

## Eval numbers

These figures come from the versioned artifact in `reports/v1`: 100 seeded scenarios per profile, seed base 42, scripted mock LLM, 2000 ms SLA.

Task success means the answer contains the ground-truth status, the run finished within the SLA, and the agent did not invent a status or serve a stale fallback as if it were fresh. Answered only means the agent returned a string. In the first Phase 1 cut, task success was defined as answered, which is why both agents showed 100%.

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% (99.5-100.0) | 53.2% (49.8-56.7) | 53.2% (49.8-56.7) | 0.0% (0.0-1.2) | 303.7 ms (303.5-303.8) |
| resilient | 100.0% (99.5-100.0) | 94.4% (92.6-95.8) | 94.4% (92.6-95.8) | 83.0% (78.0-87.1) | 366.3 ms (362.2-548.4) |

Intervals are 95% Wilson intervals for rates and bootstrap intervals for p95.

The earlier resilient agent recovered from timeouts about half the time because its circuit breaker opened after three failures inside one lookup and aborted the remaining retries. The breaker now protects the process, while each lookup keeps its own deadline and retry budget. On the timeout profile the resilient agent now scores 88.0% task success (80.2-93.0) and 78.2% recovery (65.6-87.1). Naive timeout task success is 25.0% (17.5-34.3).

| Profile | Naive task success | Resilient task success |
|---|---:|---:|
| healthy | 100.0% | 100.0% |
| timeout | 25.0% | 88.0% |
| slow | 100.0% | 100.0% |
| http_5xx | 36.0% | 93.0% |
| partial | 41.0% | 87.0% |
| stale | 41.0% | 87.0% |
| duplicate | 30.0% | 100.0% |
| mixed | 53.0% | 100.0% |

The committed baseline is `reports/v1/recovery-eval.md`. `make demo` writes a fresh run to `reports/demo/` and leaves `reports/v1` unchanged.

## SDK overhead

`python scripts/bench_sdk.py` records a two-span trace 2000 times with an in-memory exporter. On this machine the median cost was 30.7 µs and p95 was 41.2 µs. Export to the collector happens on a background thread, so a slow collector does not add that cost to the host request. If the queue is full, the SDK drops the trace and increments a drop counter.

## Load test

A 20-second Locust run against the local collector, 20 users:

| Endpoint | Requests | Failures | Throughput | p95 |
|---|---:|---:|---:|---:|
| POST `/v1/traces` | 5084 | 0 | 256 req/s | 110 ms |
| GET `/v1/traces?limit=20` | 1709 | 0 | 86 req/s | 18 ms |

These numbers are from SQLite on a small cloud VM. They are a baseline, not a capacity plan.

## Tracing SDK

```python
from traceforge.sdk import Tracer

tracer = Tracer(service_name="order-status-agent", collector_url="http://127.0.0.1:8080")

with tracer.start_trace("answer_order_question", kind="agent") as root:
    root.set_input({"question": "What is the status of order ORD-1001?"})
    with tracer.span("get_order_status", kind="tool") as span:
        span.set_input({"order_id": "ORD-1001"})
        span.record_retry(1, "timeout")
        span.set_output({"status": "shipped"})
    with tracer.span("chat.completions", kind="llm") as llm:
        llm.mark_first_token()
        llm.set_tokens(input_tokens=42, output_tokens=8)
```

Inputs and outputs pass through a redactor that strips common secret keys, bearer tokens, JWTs, emails, phone numbers, and card-like numbers.

## Collector API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/ready` | Readiness, including a storage check |
| GET | `/metrics` | Prometheus metrics |
| POST | `/v1/traces` | Ingest a completed trace |
| GET | `/v1/traces` | List traces with limit, offset, and total |
| GET | `/v1/traces/{trace_id}` | Trace tree and spans |
| GET | `/v1/traces/{trace_id}/summary` | Trace-to-text summary |
| GET | `/v1/spans/{span_id}` | Span detail |
| POST | `/v1/evals` | Store an eval report |
| GET | `/v1/evals/latest` | Latest eval report |

## Chaos profiles

`healthy`, `timeout`, `slow`, `http_5xx`, `partial`, `stale`, `duplicate`, and `mixed`.

Fault choice is a SHA-256 draw over `(seed, profile, order_id, attempt)`, so the same seed produces the same sequence. Reset with `POST /admin/reset?profile=timeout&seed=42`.

`POST /orders/{order_id}/ack` increments an ack counter once per `Idempotency-Key`. Replaying the same key returns the original result.

## Development

```bash
make lint
make typecheck
make test
```

CI runs Ruff, mypy, pytest with a coverage gate, dashboard lint and component tests, Playwright, `python -m traceforge demo`, a Docker image build, a docker-compose e2e check, and an OTLP export check against Jaeger.

The last local coverage run was 90.08% on the `traceforge` package, with CLI entry points omitted. The gate is 85%.

## Known limitations

- The default eval uses a scripted mock LLM, so the committed numbers measure tool recovery rather than model quality. A real OpenAI-compatible model can be selected with the env vars above.
- Last-known-good fallback is cleared between eval scenarios, so the committed numbers come from retries and hedging, not from cache hits.
- API-key auth is off until `TRACEFORGE_API_KEY` is set, which keeps the local demo simple.
- SQLite ingest p95 rises under concurrent writes. Compose uses Postgres for that reason.
- The dashboard helper panel shows a deterministic summary. The in-browser model rewrite is still a later phase.

## Roadmap

Phase 1 is the tracing core, chaos simulator, recovery eval, and dashboard.

Later phases:

- Model comparison on the same test cases, with pinned prompts and configs.
- A latency dashboard for p50/p95 and time to first token across runs.
- Failure replay from a stored trace.
- A cost estimator with configurable token rates.
- An eval engine for task success and output quality beyond the order-status demo.
- Regression detection in CI for quality and latency.
- The Nano helper from `NITHISH2988/nemotron-browser-lab`, reading `/v1/traces/{id}/summary` and explaining a failed trace in the dashboard panel.

## License

MIT. See [LICENSE](LICENSE).

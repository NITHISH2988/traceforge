# TraceForge

OpenTelemetry-native observability, fault-injection chaos testing, and browser-local root-cause triage for AI agents.

![TraceForge console](docs/assets/console-dark.png)

[![CI](https://github.com/NITHISH2988/traceforge/actions/workflows/ci.yml/badge.svg)](https://github.com/NITHISH2988/traceforge/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-OTLP%2FHTTP-blueviolet)
![WebGPU optional](https://img.shields.io/badge/WebGPU-optional%20local%20models-informational)

Why did the agent return the wrong answer? The model may have guessed, an upstream tool may have timed out, a retry may have served stale data, or a circuit breaker may have opened. TraceForge records the span tree, injects deterministic API faults, and classifies the failure without a server-side model call. A fresh local measurement classified 100 multi-span traces in under 0.01 ms at p95.

## Measured resilience benchmark

Published artifact: `reports/v1`. 100 seeded scenarios per profile, 8 profiles, 800 runs per agent variant, seed base 42, scripted mock LLM, 2000 ms SLA.

| Variant | Task success | Recovery | p95 latency | Notes |
|---|---:|---:|---:|---|
| Naive | 53.2% | 0.0% | 303.7 ms | One tool read, no retries |
| Resilient | 94.4% | 83.0% | 366.3 ms | Backoff, circuit breaker, idempotency keys, labelled fallback |

The resilient agent is +41.2 points of task success over the naive agent on the same fault seeds. Recovery is the share of first-attempt tool failures that still reached task success.

Profiles in the artifact: `healthy`, `timeout`, `slow`, `http_5xx`, `partial`, `stale`, `duplicate`, `mixed`.

## Quickstart

Python 3.12 and Node 22.

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
make demo
```

`make demo` builds the dashboard, starts the collector on port 8080 and the chaos service on port 8090, runs one naive and one resilient question, executes the recovery eval, and checks that the dashboard responds. It then stops those processes. Eval output goes to gitignored `reports/demo/`. The published baseline in `reports/v1` is left unchanged. The metrics strip reads `reports/v1`.

To keep the console up after the demo:

```bash
.venv/bin/python -m traceforge chaos --profile mixed --seed 42
.venv/bin/python -m traceforge collector
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080).

Compose stack, including Postgres and Jaeger:

```bash
docker compose up --build
```

Console: [http://127.0.0.1:8080](http://127.0.0.1:8080). Jaeger UI: [http://127.0.0.1:16686](http://127.0.0.1:16686). Jaeger OTLP/HTTP is on port 4318.

## Architecture

Server-side telemetry and fault injection stay in the Python services. The console classifies a stored trace locally. The default copilot answer is extractive and does not call an external LLM API. Optional MiniLM, Qwen, or Nemotron weights download from Hugging Face only after an explicit click.

![TraceForge architecture](docs/assets/architecture.svg)

The collector stores traces in SQLite by default. Compose sets `TRACEFORGE_DATABASE_URL` to Postgres. Schema changes live in Alembic migrations.

`GET /v1/traces/{trace_id}/summary` still returns the plain-text summary. Diagnosis is a separate endpoint, `GET /v1/traces/{trace_id}/diagnosis`.

## Core capabilities

1. **Span tracing.** Nested AGENT, RETRIEVAL, TOOL, and LLM spans record latency, token counts, and time to first token. The console estimates cost from those token counts with a documented price table. That figure is an estimate, not a bill. `reports/v1` does not store a cost. Spans can also export over OTLP/HTTP. CI's compose job runs `scripts/verify_otlp.py` against Jaeger.

2. **Deterministic chaos.** The mock order service injects timeout, slow, 5xx, partial, stale, and duplicate faults, plus healthy and mixed profiles. Fault choice is a SHA-256 draw over `(seed, profile, order_id, attempt)`. The resilient agent uses a request deadline, a hedged first read, retries with backoff and jitter, a circuit breaker, payload checks, idempotency keys, and a labelled last-known-good fallback.

3. **Deterministic triage.** The classifier emits `TOOL_TIMEOUT`, `HTTP_5XX`, `PARTIAL_PAYLOAD`, `STALE_PAYLOAD`, `DUPLICATE_DELIVERY`, `STALE_CACHE_FALLBACK`, `RETRY_EXHAUSTED`, `CIRCUIT_OPEN`, plus `TOOL_ERROR` and `NONE`. A fresh local measurement over 100 six-span traces put server-side diagnosis at p50 0.0065 ms and p95 0.0068 ms (`time.perf_counter`). That figure is a local measurement on this machine, not a CI gate. Console card-render and runbook-retrieval timings were not remeasured for this README, so they are omitted.

4. **Browser-local copilot.** The dashboard vendors `NITHISH2988/nemotron-browser-lab` at `144eeb86bb44b70ee072833def354a6e2a1f9dab`. The collector sends a strict CSP: `script-src 'self' 'wasm-unsafe-eval'`, with self-hosted `/ort/` assets and `useWasmCache=false` so the runtime does not import a `blob:` script. The vendored runtime can tier Nemotron 3 Nano 4B, Qwen2.5 0.5B, or extractive mode from `navigator.storage.estimate()`. This console defaults to extractive answers, a hash embedder, and IndexedDB runbook citations. The UI can load Qwen and MiniLM on request. It does not load Nemotron 4B. Qwen, MiniLM, and Nemotron time-to-first-token were not measured on this project. No real-GPU TTFT is claimed.

5. **Counterfactual replay.** Replay re-runs the same question with the stored chaos profile and seed under the resilient policy. It does not rewind the original process or rewrite the original trace. The replay result is stored as a new trace, and the console shows a before/after diff.

## Measured local latency

| Measurement | Result | How |
|---|---|---|
| Server diagnosis | p50 0.0065 ms, p95 0.0068 ms | `perf_counter`, 100 six-span traces on this machine |
| Qwen / MiniLM / Nemotron TTFT | not measured | No real-GPU TTFT was recorded for this project |

Last local coverage run: 92.33% on the `traceforge` package, with `tools.py` and `summary.py` at 100%. CLI entry points are omitted from coverage. CI fails the job below 85%. The suite collected 53 pytest cases; the live OpenAI-compatible test is skipped when `OPENAI_API_KEY` is unset, so CI runs 52 and skips 1. Vitest has 8 tests. Playwright has 4 specs.

Hygiene that is actually in the repo: CodeQL analysis in CI, Dependabot for pip, npm, GitHub Actions, and Docker, a non-root Docker image, SQLAlchemy queries rather than string-built SQL, a dashboard path check that refuses files outside the dashboard directory, and lockfiles `requirements.lock` and `dashboard/package-lock.json`.

## What is in this repo

- A Python tracing SDK with nested spans for agent steps, retrieval, tool calls, and LLM calls. Export is batched, bounded, and fail-open. Spans carry inputs and outputs, redaction, errors, retries, token counts, latency, and time to first token.
- A collector API under `/v1` that ingests traces, lists them with pagination, returns a trace tree, and serves per-span detail. It also exposes health, readiness, Prometheus metrics, and an OpenAPI document.
- An OTLP/HTTP export path so the same spans can go to Jaeger or another OpenTelemetry backend.
- A mock order-status service with named fault profiles. A separate ack endpoint proves idempotent side effects.
- A demo agent in naive and resilient variants. The resilient path never invents a status.
- A recovery eval with Wilson intervals for rates and bootstrap intervals for p95 latency.
- A TypeScript console with a trace stream, waterfall, span inspector, eval tables, and a local copilot.

The default LLM is a deterministic scripted mock, so the demo and tests run offline. Any OpenAI-compatible endpoint can be plugged in with environment variables.

Span attributes follow OpenTelemetry GenAI semantic conventions where they apply, including `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, and `gen_ai.tool.name`.

## Eval detail

Task success means the answer contains the ground-truth status, the run finished within the SLA, and the agent did not invent a status or serve a stale fallback as if it were fresh. Answered only means the agent returned a string. In the first Phase 1 cut, task success was defined as answered, which is why both agents showed 100%.

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% (99.5-100.0) | 53.2% (49.8-56.7) | 53.2% (49.8-56.7) | 0.0% (0.0-1.2) | 303.7 ms (303.5-303.8) |
| resilient | 100.0% (99.5-100.0) | 94.4% (92.6-95.8) | 94.4% (92.6-95.8) | 83.0% (78.0-87.1) | 366.3 ms (362.2-548.4) |

Intervals are 95% Wilson intervals for rates and bootstrap intervals for p95.

The earlier resilient agent recovered from timeouts about half the time because its circuit breaker opened after three failures inside one lookup and aborted the remaining retries. The breaker now protects the process, while each lookup keeps its own deadline and retry budget. On the timeout profile the resilient agent scores 88.0% task success (80.2-93.0) and 78.2% recovery (65.6-87.1). Naive timeout task success is 25.0% (17.5-34.3).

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

The committed baseline is `reports/v1/recovery-eval.md`.

## More ways to run

OpenAPI is at `/docs`. Metrics are at `/metrics`.

```bash
.venv/bin/python -m traceforge ask "What is the status of order ORD-1001?" --variant resilient
```

```bash
export TRACEFORGE_LLM=openai
export OPENAI_BASE_URL=https://api.openai.com/v1
export OPENAI_API_KEY=...
export OPENAI_MODEL=gpt-4o-mini
.venv/bin/python -m traceforge eval --n 2 --seed 42
```

`OPENAI_BASE_URL` must be an `http` or `https` URL. `pytest tests/test_openai_path.py` covers this path against a local mock server. The live test runs only when `OPENAI_API_KEY` is set, so CI skips it.

Set `TRACEFORGE_API_KEY` before exposing the collector beyond localhost.

Compose reaches Postgres, the chaos service, and Jaeger through published host ports. To confirm OTLP export from the host after the stack is up:

```bash
export TRACEFORGE_OTLP_ENDPOINT=http://127.0.0.1:4318
.venv/bin/python scripts/verify_otlp.py
```

## SDK overhead

`python scripts/bench_sdk.py` records a two-span trace 2000 times with an in-memory exporter. On the machine used for that measurement, the median cost was 30.7 µs and p95 was 41.2 µs. Export to the collector happens on a background thread. If the queue is full, the SDK drops the trace and increments a drop counter.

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
| GET | `/v1/traces/{trace_id}/diagnosis` | Deterministic root-cause card |
| GET | `/v1/spans/{span_id}` | Span detail |
| POST | `/v1/replay` | Re-run the stored question under a chosen variant |
| POST | `/v1/evals` | Store an eval report |
| GET | `/v1/evals/latest` | Latest eval report |
| GET | `/v1/benchmarks` | Published `reports/v1` artifact |

## Chaos profiles

`healthy`, `timeout`, `slow`, `http_5xx`, `partial`, `stale`, `duplicate`, and `mixed`.

Reset with `POST /admin/reset?profile=timeout&seed=42`.

`POST /orders/{order_id}/ack` increments an ack counter once per `Idempotency-Key`. Replaying the same key returns the original result.

## Development

```bash
make lint
make typecheck
make test
```

CI runs Ruff, mypy, pytest with an 85% coverage gate, dashboard lint and component tests, Playwright, `python -m traceforge demo`, a Docker image build, a docker-compose e2e check, an OTLP export check against Jaeger, and CodeQL analysis.

## Known limitations

- The default eval uses a scripted mock LLM, so the committed numbers measure tool recovery rather than model quality.
- Last-known-good fallback is cleared between eval scenarios, so the committed numbers come from retries and hedging, not from cache hits.
- API-key auth is off until `TRACEFORGE_API_KEY` is set.
- SQLite ingest p95 rises under concurrent writes. Compose uses Postgres for that reason.
- The default copilot path is extractive. Local model TTFT has not been measured here.
- The console trace list loads the latest 200 runs.

## Roadmap

Still later:

- Model comparison on the same test cases, with pinned prompts and configs.
- A latency dashboard for p50/p95 and time to first token across runs.
- An eval engine for task success and output quality beyond the order-status demo.
- Regression detection in CI for quality and latency.

## License

MIT. See [LICENSE](LICENSE).

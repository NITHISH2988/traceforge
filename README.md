# TraceForge

TraceForge records what an AI agent actually did, then scores whether it recovered when the tools around it misbehaved.

When an agent calls a tool, retrieves a document, invokes a model, and still returns the wrong answer, the useful question is which step failed. The model may have been confused. The API may have returned stale or incomplete data. A tool call may have timed out. A retry may have changed the result. TraceForge keeps that execution as a trace tree and, separately, runs the same agent against a mock service that injects those faults on purpose.

Tracing tools such as Langfuse, Phoenix, and LangSmith already cover span capture. The part this project is built around is the chaos and recovery loop: seedable unreliable APIs, a naive agent next to a resilient one, and a report that compares task success, correct answers, recovery rate, p95 latency, and retries.

## What is in this repo

- A Python tracing SDK with nested spans for agent steps, retrieval, tool calls, and LLM calls. Spans carry inputs and outputs, a redaction hook, errors, retries, token counts, latency, and time to first token for streaming.
- A collector API that ingests traces, lists them, returns a trace tree, and serves per-span detail.
- A mock order-status service with named fault profiles: timeout, slow, 5xx, partial payload, stale data, and duplicate delivery.
- A demo agent that answers order-status questions, in naive and resilient variants. The resilient path uses timeouts, retries with backoff and jitter, a circuit breaker, payload checks, fallback, and idempotency keys.
- A recovery eval that runs seeded scenarios and writes JSON and Markdown reports.
- A dashboard with a trace list, waterfall, span detail, eval tables, and a helper panel.

The default LLM is a deterministic scripted mock, so the demo and tests run offline. Any OpenAI-compatible endpoint can be plugged in with environment variables.

Span attributes follow OpenTelemetry GenAI semantic conventions where they apply, including `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, and `gen_ai.tool.name`. TraceForge-specific recovery fields use a `traceforge.*` prefix.

## Architecture

```mermaid
flowchart LR
  subgraph agent["Demo agent"]
    Q[Order question] --> R[Retrieval]
    R --> T[Order tool]
    T --> L[LLM]
  end

  SDK[Tracing SDK] --> COL[Collector API]
  agent --> SDK
  T --> CHAOS[Chaos order service]
  COL --> DB[(SQLite or Postgres)]
  COL --> UI[Dashboard]
  EVAL[Recovery eval] --> CHAOS
  EVAL --> agent
  EVAL --> COL
  UI --> SUM["Trace summary seam"]
```

The collector stores traces in SQLite by default. Set `TRACEFORGE_DATABASE_URL` to a Postgres URL when you want the compose stack.

`GET /v1/traces/{trace_id}/summary` turns a stored trace into plain text. The dashboard helper panel shows that summary today. A later in-browser model can rewrite the same summary in ordinary language without changing the collector contract.

## Quickstart

Python 3.12 and Node 22 are enough for the local path.

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
make demo
```

`make demo` builds the dashboard, starts the collector on port 8080 and the chaos service on port 8090, runs a naive and a resilient question, executes the recovery eval, and checks that the dashboard responds.

To keep the UI up after a demo:

```bash
# terminal 1
.venv/bin/python -m traceforge chaos --profile mixed --seed 42

# terminal 2
.venv/bin/python -m traceforge collector
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080).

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
```

Postgres and both services:

```bash
docker compose up --build
```

The compose file points the collector at Postgres. SQLite remains the default when you run the processes directly.

## Eval numbers

These figures come from `make demo` on this tree: 8 seeded scenarios per fault profile, seed base 42, scripted mock LLM, 8 profiles.

| Variant | Task success | Correct answer | Recovery rate | p95 latency | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 62.5% | 0.0% | 407.9 ms | 0.00 |
| resilient | 100.0% | 84.4% | 50.0% | 866.3 ms | 0.25 |

Both agents always returned an answer. The naive agent never recovered from a failed first tool call. The resilient agent recovered on half of those failed-first runs and lifted the correct-answer rate from 62.5% to 84.4%. Its p95 is higher because timeout retries wait out the mock service.

A few profile-level results from the same run:

| Profile | Naive correct | Resilient correct | What changed |
|---|---:|---:|---|
| healthy | 100.0% | 100.0% | No faults. Both agents match. |
| timeout | 25.0% | 50.0% | Retries recovered some hung calls. Remaining misses exhausted the retry budget. |
| http_5xx | 62.5% | 87.5% | Retries after 503s. |
| stale | 37.5% | 75.0% | The resilient agent rejected old payloads and retried. |
| duplicate | 50.0% | 100.0% | The resilient parser selected the delivery for the requested order. |
| mixed | 75.0% | 100.0% | Combined faults on this seed set. |

The full table is in `reports/recovery-eval.md`. Re-running `make demo` regenerates it from the same seeds.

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

Inputs and outputs pass through a redactor that strips common secret keys, bearer tokens, and email addresses. Pass a custom redactor to `Tracer` if a payload needs a stricter rule.

## Collector API

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/traces` | Ingest a completed trace |
| GET | `/v1/traces` | List traces |
| GET | `/v1/traces/{trace_id}` | Trace tree and spans |
| GET | `/v1/traces/{trace_id}/summary` | Trace-to-text summary |
| GET | `/v1/spans/{span_id}` | Span detail |
| POST | `/v1/evals` | Store an eval report |
| GET | `/v1/evals/latest` | Latest eval report |

## Chaos profiles

`healthy`, `timeout`, `slow`, `http_5xx`, `partial`, `stale`, `duplicate`, and `mixed`.

Fault choice is a SHA-256 draw over `(seed, profile, order_id, attempt)`, so the same seed produces the same sequence. Reset with `POST /admin/reset?profile=timeout&seed=42`.

## Development

```bash
make lint
make typecheck
make test
```

CI runs Ruff, mypy, pytest, the dashboard build, `python -m traceforge demo`, and a Docker image build.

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

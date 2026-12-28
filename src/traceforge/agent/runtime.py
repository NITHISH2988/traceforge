"""Demo agent that answers order-status questions in naive or resilient mode."""

from __future__ import annotations

import random
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from traceforge.agent.circuit import CircuitBreaker, CircuitOpenError
from traceforge.agent.retrieval import retrieve
from traceforge.agent.tools import ToolError, fetch_order, parse_naive, parse_resilient
from traceforge.llm.base import LLMClient
from traceforge.sdk import semconv
from traceforge.sdk.tracer import Tracer

Variant = Literal["naive", "resilient"]


@dataclass
class AgentResult:
    question: str
    order_id: str
    variant: Variant
    answer: str
    success: bool
    tool_ok: bool
    first_attempt_failed: bool
    retries: int
    latency_ms: float
    trace_id: str | None
    order: dict[str, Any] | None = None
    error: str | None = None
    fallback_used: bool = False
    extras: dict[str, Any] = field(default_factory=dict)


def extract_order_id(question: str) -> str:
    for token in question.replace("?", " ").split():
        if token.upper().startswith("ORD-"):
            return token.upper().rstrip(".,")
    raise ValueError(f"no order id found in question: {question}")


def run_agent(
    question: str,
    *,
    variant: Variant,
    tracer: Tracer,
    llm: LLMClient,
    chaos_url: str,
    chaos_profile: str = "healthy",
    chaos_seed: int = 42,
    http_client: httpx.Client | None = None,
) -> AgentResult:
    order_id = extract_order_id(question)
    owns_client = http_client is None
    client = http_client or httpx.Client()
    started = time.perf_counter()
    retries = 0
    first_attempt_failed = False
    fallback_used = False
    order: dict[str, Any] | None = None
    tool_ok = False
    error: str | None = None
    answer = ""
    trace_id: str | None = None

    try:
        with tracer.start_trace(
            "answer_order_question",
            kind="agent",
            attributes={
                semconv.TF_AGENT_VARIANT: variant,
                semconv.TF_CHAOS_PROFILE: chaos_profile,
                semconv.TF_CHAOS_SEED: chaos_seed,
                "order.id": order_id,
            },
        ) as root:
            trace_id = root.trace_id
            root.set_input({"question": question, "variant": variant})

            with tracer.span("retrieve_policy", kind="retrieval") as span:
                span.set_input({"query": question})
                docs = retrieve(question)
                span.set_output(docs)
                span.set_attribute("traceforge.retrieval.hit_count", len(docs))

            try:
                if variant == "naive":
                    order, first_attempt_failed = _naive_tool(tracer, client, chaos_url, order_id)
                else:
                    order, retries, first_attempt_failed, fallback_used = _resilient_tool(
                        tracer, client, chaos_url, order_id
                    )
                tool_ok = order is not None and bool(order.get("status"))
            except Exception as exc:
                error = str(exc)
                tool_ok = False
                first_attempt_failed = True

            answer = _generate(tracer, llm, question, order_id, docs, order, error)
            root.set_output({"answer": answer, "tool_ok": tool_ok})
            if not tool_ok:
                root.set_attribute(semconv.TF_RECOVERED, False)
            elif first_attempt_failed:
                root.set_attribute(semconv.TF_RECOVERED, True)
    finally:
        if owns_client:
            client.close()

    latency_ms = (time.perf_counter() - started) * 1000
    return AgentResult(
        question=question,
        order_id=order_id,
        variant=variant,
        answer=answer,
        success=bool(answer),
        tool_ok=tool_ok,
        first_attempt_failed=first_attempt_failed,
        retries=retries,
        latency_ms=latency_ms,
        trace_id=trace_id,
        order=order,
        error=error,
        fallback_used=fallback_used,
    )


def _naive_tool(
    tracer: Tracer,
    client: httpx.Client,
    chaos_url: str,
    order_id: str,
) -> tuple[dict[str, Any], bool]:
    with tracer.span("get_order_status", kind="tool") as span:
        span.set_input({"order_id": order_id, "timeout_s": 0.4})
        try:
            payload = fetch_order(client, chaos_url, order_id, timeout_s=0.4)
            order = parse_naive(payload, order_id)
            span.set_output(order)
            if not order.get("status"):
                span.record_error("partial payload missing status")
                return order, True
            return order, False
        except Exception as exc:
            span.record_error(exc)
            raise


def _resilient_tool(
    tracer: Tracer,
    client: httpx.Client,
    chaos_url: str,
    order_id: str,
) -> tuple[dict[str, Any] | None, int, bool, bool]:
    breaker = CircuitBreaker(failure_threshold=3, reset_timeout_s=0.4)
    idempotency_key = str(uuid.uuid4())
    retries = 0
    first_attempt_failed = False
    last_error: Exception | None = None
    max_attempts = 4

    with tracer.span("get_order_status", kind="tool") as span:
        span.set_input(
            {
                "order_id": order_id,
                "timeout_s": 0.25,
                "idempotency_key": idempotency_key,
                "max_attempts": max_attempts,
            }
        )
        for attempt in range(1, max_attempts + 1):
            try:
                breaker.before_call()
                payload = fetch_order(
                    client,
                    chaos_url,
                    order_id,
                    timeout_s=0.25,
                    idempotency_key=idempotency_key,
                )
                order = parse_resilient(payload, order_id)
                breaker.record_success()
                span.set_output(order)
                span.set_attribute(semconv.TF_RETRY_COUNT, retries)
                return order, retries, first_attempt_failed, False
            except CircuitOpenError as exc:
                last_error = exc
                span.add_event("circuit_open", {"attempt": attempt})
                break
            except ToolError as exc:
                last_error = exc
                breaker.record_failure()
                if attempt == 1:
                    first_attempt_failed = True
                if not exc.retryable or attempt == max_attempts:
                    break
                retries += 1
                span.record_retry(attempt, str(exc))
                # A completed but invalid payload is a new read, so rotate the key.
                # Timeouts keep the same key in case the server already finished.
                if "timeout" not in str(exc):
                    idempotency_key = str(uuid.uuid4())
                _backoff(attempt)
            except Exception as exc:
                last_error = exc
                breaker.record_failure()
                if attempt == 1:
                    first_attempt_failed = True
                break

        fallback = _fallback_order(order_id)
        if fallback is not None:
            span.add_event("fallback", {"source": "policy_cache"})
            span.set_output(fallback)
            span.set_attribute("traceforge.fallback.used", True)
            return fallback, retries, first_attempt_failed, True

        if last_error is not None:
            span.record_error(last_error)
            raise last_error
        raise ToolError("order lookup failed")


def _fallback_order(order_id: str) -> dict[str, Any] | None:
    """Last-resort fallback: refuse to invent a status.

    A cached last-known-good value would be used here in a longer-running
    process. The demo eval resets the mock between scenarios, so the honest
    fallback is to return nothing and let the LLM say the status is unconfirmed.
    """
    return None


def _backoff(attempt: int) -> None:
    base = 0.02 * (2 ** (attempt - 1))
    jitter = random.uniform(0, 0.02)
    time.sleep(base + jitter)


def _generate(
    tracer: Tracer,
    llm: LLMClient,
    question: str,
    order_id: str,
    docs: list[dict[str, str]],
    order: dict[str, Any] | None,
    error: str | None,
) -> str:
    retrieved = "\n".join(f"- {doc['text']}" for doc in docs)
    if order and order.get("status"):
        tool_block = f"TOOL_RESULT\norder_id={order_id}\nstatus={order['status']}\npayload={order}"
    else:
        tool_block = f"TOOL_ERROR\nstatus unavailable for {order_id}\nerror={error or 'unknown'}"

    messages = [
        {
            "role": "system",
            "content": (
                "Answer the customer using only the tool result. "
                "If the tool failed, say the status could not be confirmed."
            ),
        },
        {
            "role": "user",
            "content": f"QUESTION: {question}\nRETRIEVED:\n{retrieved}\n{tool_block}",
        },
    ]

    with tracer.span("chat.completions", kind="llm") as span:
        span.set_input({"messages": messages})
        span.set_attribute(semconv.GEN_AI_PROVIDER_NAME, llm.provider)
        span.set_attribute(semconv.GEN_AI_SYSTEM, llm.provider)
        span.set_attribute(semconv.GEN_AI_REQUEST_MODEL, llm.model)
        chunks: list[str] = []
        for token in llm.stream(messages):
            if not chunks:
                span.mark_first_token()
            chunks.append(token)
        text = "".join(chunks).strip()
        span.set_output({"text": text})
        span.set_tokens(input_tokens=len(messages[1]["content"].split()), output_tokens=len(text.split()))
        span.set_attribute(semconv.GEN_AI_RESPONSE_MODEL, llm.model)
        return text

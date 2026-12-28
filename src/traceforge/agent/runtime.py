"""Demo agent that answers order-status questions in naive or resilient mode."""

from __future__ import annotations

import random
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx

from traceforge.agent.cache import ORDER_CACHE
from traceforge.agent.circuit import CircuitBreaker, CircuitOpenError
from traceforge.agent.retrieval import retrieve
from traceforge.agent.tools import ToolError, ack_order, fetch_order, parse_naive, parse_resilient
from traceforge.llm.base import LLMClient
from traceforge.sdk import semconv
from traceforge.sdk.tracer import Tracer

Variant = Literal["naive", "resilient"]

NAIVE_TIMEOUT_S = 0.30
RESILIENT_TIMEOUT_S = 0.18
RESILIENT_DEADLINE_S = 1.6
RESILIENT_MAX_ATTEMPTS = 5
HEDGE_AFTER_S = 0.10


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
    invented: bool = False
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
    invented = False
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
                tool_ok = order is not None and bool(order.get("status")) and not fallback_used
            except Exception as exc:
                error = str(exc)
                tool_ok = False
                first_attempt_failed = True

            if order and order.get("status") and not order.get("stale"):
                ORDER_CACHE.put(order_id, order)
                if variant == "resilient":
                    _ack(tracer, client, chaos_url, order_id)

            answer = _generate(tracer, llm, question, order_id, docs, order, error, fallback_used)
            root.set_output({"answer": answer, "tool_ok": tool_ok, "fallback_used": fallback_used})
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
        invented=invented,
    )


def _naive_tool(
    tracer: Tracer,
    client: httpx.Client,
    chaos_url: str,
    order_id: str,
) -> tuple[dict[str, Any], bool]:
    with tracer.span("get_order_status", kind="tool") as span:
        span.set_input({"order_id": order_id, "timeout_s": NAIVE_TIMEOUT_S})
        try:
            payload = fetch_order(client, chaos_url, order_id, timeout_s=NAIVE_TIMEOUT_S)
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
    breaker = CircuitBreaker(failure_threshold=12, reset_timeout_s=0.4)
    idempotency_key = str(uuid.uuid4())
    retries = 0
    first_attempt_failed = False
    last_error: Exception | None = None
    deadline = time.monotonic() + RESILIENT_DEADLINE_S

    with tracer.span("get_order_status", kind="tool") as span:
        span.set_input(
            {
                "order_id": order_id,
                "timeout_s": RESILIENT_TIMEOUT_S,
                "deadline_s": RESILIENT_DEADLINE_S,
                "idempotency_key": idempotency_key,
                "max_attempts": RESILIENT_MAX_ATTEMPTS,
            }
        )
        for attempt in range(1, RESILIENT_MAX_ATTEMPTS + 1):
            remaining = deadline - time.monotonic()
            if remaining <= 0.02:
                last_error = ToolError("request deadline exceeded")
                span.add_event("deadline", {"attempt": attempt})
                break
            timeout_s = min(RESILIENT_TIMEOUT_S, remaining)
            try:
                breaker.before_call()
                if attempt == 1:
                    payload = _hedged_fetch(client, chaos_url, order_id, timeout_s, idempotency_key)
                else:
                    payload = fetch_order(
                        client,
                        chaos_url,
                        order_id,
                        timeout_s=timeout_s,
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
                if not exc.retryable or attempt == RESILIENT_MAX_ATTEMPTS:
                    break
                retries += 1
                span.record_retry(attempt, str(exc))
                if "timeout" not in str(exc):
                    idempotency_key = str(uuid.uuid4())
                _backoff(attempt, deadline)
            except Exception as exc:
                last_error = exc
                breaker.record_failure()
                if attempt == 1:
                    first_attempt_failed = True
                break

        cached = ORDER_CACHE.get(order_id)
        if cached is not None:
            span.add_event("fallback", {"source": "last_known_good", "stale": True})
            span.set_output(cached)
            span.set_attribute("traceforge.fallback.used", True)
            span.set_attribute("traceforge.fallback.stale", True)
            return cached, retries, first_attempt_failed, True

        if last_error is not None:
            span.record_error(last_error)
            raise last_error
        raise ToolError("order lookup failed")


def _hedged_fetch(
    client: httpx.Client,
    chaos_url: str,
    order_id: str,
    timeout_s: float,
    idempotency_key: str,
) -> dict[str, Any]:
    """Start a second read if the first attempt is still outstanding after HEDGE_AFTER_S."""

    def _call(key: str) -> dict[str, Any]:
        return fetch_order(client, chaos_url, order_id, timeout_s=timeout_s, idempotency_key=key)

    with ThreadPoolExecutor(max_workers=2) as pool:
        primary = pool.submit(_call, idempotency_key)
        done, _ = wait([primary], timeout=HEDGE_AFTER_S)
        if primary in done:
            return primary.result()
        hedge = pool.submit(_call, str(uuid.uuid4()))
        finished, pending = wait([primary, hedge], timeout=timeout_s)
        for future in (primary, hedge):
            if future in finished:
                try:
                    return future.result()
                except ToolError:
                    continue
        for future in pending:
            future.cancel()
        raise ToolError(f"timeout calling order service for {order_id}")


def _ack(tracer: Tracer, client: httpx.Client, chaos_url: str, order_id: str) -> None:
    key = f"ack-{order_id}-{uuid.uuid4()}"
    with tracer.span("ack_order", kind="tool") as span:
        span.set_input({"order_id": order_id, "idempotency_key": key})
        first = ack_order(client, chaos_url, order_id, idempotency_key=key)
        second = ack_order(client, chaos_url, order_id, idempotency_key=key)
        span.set_output({"first": first, "replay": second})
        if first.get("ack_count") != second.get("ack_count"):
            span.record_error("idempotent ack replay changed ack_count")


def _backoff(attempt: int, deadline: float) -> None:
    base = 0.02 * (2 ** (attempt - 1))
    jitter = random.uniform(0, 0.02)
    sleep_for = min(base + jitter, max(0.0, deadline - time.monotonic() - 0.02))
    if sleep_for > 0:
        time.sleep(sleep_for)


def _generate(
    tracer: Tracer,
    llm: LLMClient,
    question: str,
    order_id: str,
    docs: list[dict[str, str]],
    order: dict[str, Any] | None,
    error: str | None,
    fallback_used: bool,
) -> str:
    retrieved = "\n".join(f"- {doc['text']}" for doc in docs)
    if order and order.get("status") and fallback_used:
        tool_block = (
            f"TOOL_RESULT\norder_id={order_id}\nstatus={order['status']}\n"
            f"stale=true\nsource=last_known_good\npayload={order}"
        )
    elif order and order.get("status"):
        tool_block = f"TOOL_RESULT\norder_id={order_id}\nstatus={order['status']}\npayload={order}"
    else:
        tool_block = f"TOOL_ERROR\nstatus unavailable for {order_id}\nerror={error or 'unknown'}"

    messages = [
        {
            "role": "system",
            "content": (
                "Answer the customer using only the tool result. "
                "If the tool failed, say the status could not be confirmed. "
                "If the payload is marked stale, say the status is last known and may be stale."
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

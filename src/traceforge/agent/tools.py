"""Order-status tool client used by naive and resilient agents."""

from __future__ import annotations

from typing import Any

import httpx


class ToolError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


def ack_order(
    client: httpx.Client,
    chaos_url: str,
    order_id: str,
    *,
    idempotency_key: str,
    timeout_s: float = 0.4,
) -> dict[str, Any]:
    try:
        response = client.post(
            f"{chaos_url.rstrip('/')}/orders/{order_id}/ack",
            headers={"Idempotency-Key": idempotency_key},
            timeout=timeout_s,
        )
    except httpx.HTTPError as exc:
        raise ToolError(f"ack failed for {order_id}: {exc}") from exc
    if response.status_code >= 400:
        raise ToolError(f"ack returned {response.status_code}")
    payload = response.json()
    if not isinstance(payload, dict):
        raise ToolError("ack returned a non-object payload")
    return payload


def fetch_order(
    client: httpx.Client,
    chaos_url: str,
    order_id: str,
    *,
    timeout_s: float,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    headers = {}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    try:
        response = client.get(
            f"{chaos_url.rstrip('/')}/orders/{order_id}",
            headers=headers,
            timeout=timeout_s,
        )
    except httpx.TimeoutException as exc:
        raise ToolError(f"timeout calling order service for {order_id}") from exc
    except httpx.HTTPError as exc:
        raise ToolError(f"transport error calling order service: {exc}") from exc

    if response.status_code >= 500:
        raise ToolError(f"order service returned {response.status_code}")
    if response.status_code == 404:
        raise ToolError(f"unknown order {order_id}", retryable=False)
    if response.status_code >= 400:
        raise ToolError(f"order service returned {response.status_code}", retryable=False)
    payload = response.json()
    if not isinstance(payload, dict):
        raise ToolError("order service returned a non-object payload")
    return payload


def parse_naive(payload: dict[str, Any], order_id: str) -> dict[str, Any]:
    order = payload.get("order")
    if not isinstance(order, dict):
        raise ToolError("naive parser expected an order object")
    if order.get("order_id") not in {None, order_id}:
        raise ToolError("naive parser received a mismatched order id")
    return order


def parse_resilient(payload: dict[str, Any], order_id: str) -> dict[str, Any]:
    if payload.get("duplicate") and isinstance(payload.get("deliveries"), list):
        matches = [
            item for item in payload["deliveries"] if isinstance(item, dict) and item.get("order_id") == order_id
        ]
        if not matches:
            raise ToolError("duplicate delivery did not include the requested order")
        order = matches[-1]
    else:
        raw_order = payload.get("order")
        if not isinstance(raw_order, dict):
            raise ToolError("resilient parser expected an order object")
        order = raw_order

    if order.get("order_id") != order_id:
        raise ToolError("order payload id did not match the requested order")
    if not order.get("status"):
        raise ToolError("order payload is missing status")
    if order.get("stale") or order.get("fresh") is False:
        raise ToolError("order payload is stale or incomplete")
    return order

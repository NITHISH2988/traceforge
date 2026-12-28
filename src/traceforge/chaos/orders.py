"""Canonical order records used as ground truth for the demo agent and evals."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

ORDERS: dict[str, dict[str, Any]] = {
    "ORD-1001": {
        "order_id": "ORD-1001",
        "status": "shipped",
        "carrier": "BlueDart",
        "eta": "2026-12-30",
        "updated_at": "2026-12-28T04:10:00Z",
        "items": [{"sku": "KB-88", "qty": 1}],
    },
    "ORD-1002": {
        "order_id": "ORD-1002",
        "status": "processing",
        "carrier": None,
        "eta": "2027-01-03",
        "updated_at": "2026-12-28T03:40:00Z",
        "items": [{"sku": "MN-27", "qty": 2}],
    },
    "ORD-1003": {
        "order_id": "ORD-1003",
        "status": "delivered",
        "carrier": "Delhivery",
        "eta": "2026-12-26",
        "updated_at": "2026-12-26T18:05:00Z",
        "items": [{"sku": "HS-11", "qty": 1}],
    },
    "ORD-1004": {
        "order_id": "ORD-1004",
        "status": "cancelled",
        "carrier": None,
        "eta": None,
        "updated_at": "2026-12-27T11:22:00Z",
        "items": [{"sku": "CB-02", "qty": 1}],
    },
    "ORD-1005": {
        "order_id": "ORD-1005",
        "status": "delayed",
        "carrier": "DTDC",
        "eta": "2027-01-06",
        "updated_at": "2026-12-28T01:15:00Z",
        "items": [{"sku": "LP-64", "qty": 1}],
    },
}

STALE_STATUS = {
    "shipped": "processing",
    "processing": "pending",
    "delivered": "shipped",
    "cancelled": "processing",
    "delayed": "shipped",
}


def get_order(order_id: str) -> dict[str, Any] | None:
    record = ORDERS.get(order_id)
    return None if record is None else deepcopy(record)


def list_order_ids() -> list[str]:
    return list(ORDERS.keys())

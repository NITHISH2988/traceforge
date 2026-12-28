"""Mock order-status service with configurable, seedable fault injection."""

from __future__ import annotations

import asyncio
import os
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse

from traceforge.chaos.faults import choose_fault
from traceforge.chaos.orders import STALE_STATUS, get_order, list_order_ids
from traceforge.chaos.profiles import get_profile


class ChaosState:
    def __init__(self, profile: str, seed: int) -> None:
        self.profile_name = profile
        self.seed = seed
        self.attempts: dict[str, int] = {}
        self.idempotency: dict[str, dict[str, Any]] = {}
        self.last_delivery: dict[str, Any] | None = None
        self.ack_counts: dict[str, int] = {}
        self.side_effects: dict[str, dict[str, Any]] = {}

    def reset(self, profile: str | None = None, seed: int | None = None) -> None:
        if profile is not None:
            self.profile_name = profile
        if seed is not None:
            self.seed = seed
        self.attempts.clear()
        self.idempotency.clear()
        self.last_delivery = None
        self.ack_counts.clear()
        self.side_effects.clear()

    def next_attempt(self, order_id: str) -> int:
        key = f"{self.seed}:{self.profile_name}:{order_id}"
        self.attempts[key] = self.attempts.get(key, 0) + 1
        return self.attempts[key]


def create_chaos_app(
    *,
    profile: str | None = None,
    seed: int | None = None,
) -> FastAPI:
    profile_name = profile or os.environ.get("TRACEFORGE_CHAOS_PROFILE", "healthy")
    seed_value = seed if seed is not None else int(os.environ.get("TRACEFORGE_CHAOS_SEED", "42"))
    state = ChaosState(profile_name, seed_value)

    app = FastAPI(title="TraceForge Chaos Order Service", version="0.1.0")
    app.state.chaos = state

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "profile": state.profile_name, "seed": state.seed}

    @app.get("/admin/config")
    def get_config() -> dict[str, Any]:
        profile_obj = get_profile(state.profile_name)
        return {
            "profile": state.profile_name,
            "seed": state.seed,
            "description": profile_obj.description,
            "orders": list_order_ids(),
        }

    @app.post("/admin/reset")
    def reset(
        profile: str | None = Query(default=None),
        seed: int | None = Query(default=None),
    ) -> dict[str, Any]:
        if profile is not None:
            get_profile(profile)
        state.reset(profile=profile, seed=seed)
        return {"profile": state.profile_name, "seed": state.seed, "status": "reset"}

    @app.post("/orders/{order_id}/ack")
    def ack_order(
        order_id: str,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        if get_order(order_id) is None:
            raise HTTPException(status_code=404, detail=f"unknown order {order_id}")
        if idempotency_key and idempotency_key in state.side_effects:
            cached = state.side_effects[idempotency_key]
            return JSONResponse(cached["body"], status_code=cached["status_code"])
        state.ack_counts[order_id] = state.ack_counts.get(order_id, 0) + 1
        body = {"order_id": order_id, "acked": True, "ack_count": state.ack_counts[order_id]}
        if idempotency_key:
            state.side_effects[idempotency_key] = {"status_code": 200, "body": body}
        return JSONResponse(body, status_code=200)

    @app.get("/orders/{order_id}/ack")
    def ack_status(order_id: str) -> dict[str, Any]:
        return {"order_id": order_id, "ack_count": state.ack_counts.get(order_id, 0)}

    @app.get("/orders/{order_id}")
    async def get_order_status(
        order_id: str,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        if idempotency_key and idempotency_key in state.idempotency:
            cached = state.idempotency[idempotency_key]
            return JSONResponse(cached["body"], status_code=cached["status_code"])

        record = get_order(order_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"unknown order {order_id}")

        attempt = state.next_attempt(order_id)
        profile_obj = get_profile(state.profile_name)
        fault = choose_fault(profile_obj, state.seed, order_id, attempt)

        if fault.kind == "timeout":
            await asyncio.sleep(fault.delay_s)
            body = {"order_id": order_id, "status": "timeout", "attempt": attempt}
            return JSONResponse(body, status_code=504)

        if fault.kind == "slow":
            await asyncio.sleep(fault.delay_s)

        if fault.kind == "http_5xx":
            body = {"error": "upstream_unavailable", "attempt": attempt}
            return JSONResponse(body, status_code=503)

        payload = dict(record)
        payload["attempt"] = attempt
        payload["fresh"] = True

        if fault.kind == "partial":
            payload.pop("status", None)
            payload["fresh"] = False
            payload["incomplete"] = True
        elif fault.kind == "stale":
            payload["status"] = STALE_STATUS[str(record["status"])]
            payload["updated_at"] = "2026-12-20T00:00:00Z"
            payload["fresh"] = False
            payload["stale"] = True
        elif fault.kind == "duplicate":
            previous = state.last_delivery or {
                "order_id": "ORD-0000",
                "status": "unknown",
                "updated_at": "2026-12-19T00:00:00Z",
            }
            payload = {
                "duplicate": True,
                "deliveries": [previous, dict(record, attempt=attempt, fresh=True)],
                "attempt": attempt,
            }

        envelope = {"order": payload} if fault.kind != "duplicate" else payload
        state.last_delivery = dict(record)
        _remember(state, idempotency_key, 200, envelope)
        headers = {"X-TraceForge-Fault": fault.kind, "X-TraceForge-Attempt": str(attempt)}
        return JSONResponse(envelope, status_code=200, headers=headers)

    return app


def _remember(
    state: ChaosState,
    idempotency_key: str | None,
    status_code: int,
    body: dict[str, Any],
) -> None:
    if idempotency_key:
        state.idempotency[idempotency_key] = {"status_code": status_code, "body": body}

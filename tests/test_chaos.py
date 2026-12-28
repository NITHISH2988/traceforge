import httpx


def test_healthy_order_payload(chaos_server):
    httpx.post(f"{chaos_server}/admin/reset", params={"profile": "healthy", "seed": 1})
    response = httpx.get(f"{chaos_server}/orders/ORD-1001")
    assert response.status_code == 200
    body = response.json()
    assert body["order"]["status"] == "shipped"
    assert body["order"]["fresh"] is True


def test_seeded_faults_are_reproducible(chaos_server):
    def run() -> list[int]:
        httpx.post(f"{chaos_server}/admin/reset", params={"profile": "http_5xx", "seed": 99})
        codes = []
        for _ in range(6):
            codes.append(httpx.get(f"{chaos_server}/orders/ORD-1002").status_code)
        return codes

    assert run() == run()


def test_partial_and_stale_and_duplicate_profiles(chaos_server):
    seen = {"partial": False, "stale": False, "duplicate": False}
    for profile in seen:
        for seed in range(1, 30):
            httpx.post(f"{chaos_server}/admin/reset", params={"profile": profile, "seed": seed})
            response = httpx.get(f"{chaos_server}/orders/ORD-1003")
            if response.status_code != 200:
                continue
            body = response.json()
            if profile == "partial" and "status" not in body.get("order", {}):
                seen["partial"] = True
            if profile == "stale" and body.get("order", {}).get("stale"):
                seen["stale"] = True
            if profile == "duplicate" and body.get("duplicate"):
                seen["duplicate"] = True
            if seen[profile]:
                break
    assert all(seen.values())


def test_idempotency_replays_success(chaos_server):
    httpx.post(f"{chaos_server}/admin/reset", params={"profile": "healthy", "seed": 3})
    headers = {"Idempotency-Key": "abc-123"}
    first = httpx.get(f"{chaos_server}/orders/ORD-1004", headers=headers).json()
    second = httpx.get(f"{chaos_server}/orders/ORD-1004", headers=headers).json()
    assert first == second

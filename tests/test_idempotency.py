import httpx


def test_ack_retries_do_not_double_apply(chaos_server):
    httpx.post(f"{chaos_server}/admin/reset", params={"profile": "healthy", "seed": 1})
    headers = {"Idempotency-Key": "ack-1"}
    first = httpx.post(f"{chaos_server}/orders/ORD-1001/ack", headers=headers).json()
    second = httpx.post(f"{chaos_server}/orders/ORD-1001/ack", headers=headers).json()
    third = httpx.post(f"{chaos_server}/orders/ORD-1001/ack", headers={"Idempotency-Key": "ack-2"}).json()
    status = httpx.get(f"{chaos_server}/orders/ORD-1001/ack").json()
    assert first["ack_count"] == 1
    assert second["ack_count"] == 1
    assert third["ack_count"] == 2
    assert status["ack_count"] == 2


def test_duplicate_get_replay_is_stable(chaos_server):
    httpx.post(f"{chaos_server}/admin/reset", params={"profile": "healthy", "seed": 4})
    headers = {"Idempotency-Key": "get-1"}
    first = httpx.get(f"{chaos_server}/orders/ORD-1002", headers=headers).json()
    second = httpx.get(f"{chaos_server}/orders/ORD-1002", headers=headers).json()
    assert first == second

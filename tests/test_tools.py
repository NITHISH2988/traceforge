import httpx
import pytest

from traceforge.agent.tools import ToolError, ack_order, fetch_order, parse_naive, parse_resilient


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_order_success_and_idempotency_header():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Idempotency-Key"] == "k1"
        return httpx.Response(200, json={"order": {"order_id": "ORD-1001", "status": "shipped"}})

    with _client(handler) as client:
        payload = fetch_order(client, "http://chaos", "ORD-1001", timeout_s=0.2, idempotency_key="k1")
    assert payload["order"]["status"] == "shipped"


def test_fetch_order_timeout_and_transport_errors():
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("slow", request=request)

    def transport_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with _client(timeout_handler) as client, pytest.raises(ToolError, match="timeout"):
        fetch_order(client, "http://chaos", "ORD-1001", timeout_s=0.1)
    with _client(transport_handler) as client, pytest.raises(ToolError, match="transport error"):
        fetch_order(client, "http://chaos", "ORD-1001", timeout_s=0.1)


def test_fetch_order_http_error_classes():
    cases = [
        (503, "returned 503", True),
        (404, "unknown order", False),
        (400, "returned 400", False),
    ]
    for status, match, retryable in cases:
        with _client(lambda request, status=status: httpx.Response(status, json={"detail": "no"})) as client:
            with pytest.raises(ToolError, match=match) as caught:
                fetch_order(client, "http://chaos", "ORD-1001", timeout_s=0.2)
            assert caught.value.retryable is retryable


def test_fetch_order_rejects_non_object_payload():
    with (
        _client(lambda request: httpx.Response(200, json=["not", "an", "object"])) as client,
        pytest.raises(ToolError, match="non-object"),
    ):
        fetch_order(client, "http://chaos", "ORD-1001", timeout_s=0.2)


def test_ack_order_paths():
    with _client(lambda request: httpx.Response(200, json={"acked": True})) as client:
        assert ack_order(client, "http://chaos", "ORD-1001", idempotency_key="a")["acked"] is True

    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("nope", request=request)

    with _client(boom) as client, pytest.raises(ToolError, match="ack failed"):
        ack_order(client, "http://chaos", "ORD-1001", idempotency_key="a")
    with (
        _client(lambda request: httpx.Response(500, json={})) as client,
        pytest.raises(ToolError, match="ack returned 500"),
    ):
        ack_order(client, "http://chaos", "ORD-1001", idempotency_key="a")
    with (
        _client(lambda request: httpx.Response(200, json=["bad"])) as client,
        pytest.raises(ToolError, match="non-object"),
    ):
        ack_order(client, "http://chaos", "ORD-1001", idempotency_key="a")


def test_parse_naive_and_resilient_edge_cases():
    with pytest.raises(ToolError, match="order object"):
        parse_naive({}, "ORD-1001")
    with pytest.raises(ToolError, match="mismatched"):
        parse_naive({"order": {"order_id": "ORD-9999"}}, "ORD-1001")
    assert parse_naive({"order": {"status": "shipped"}}, "ORD-1001")["status"] == "shipped"

    with pytest.raises(ToolError, match="duplicate delivery"):
        parse_resilient({"duplicate": True, "deliveries": [{"order_id": "ORD-2"}]}, "ORD-1001")
    order = parse_resilient(
        {"duplicate": True, "deliveries": [{"order_id": "ORD-1001", "status": "shipped", "fresh": True}]},
        "ORD-1001",
    )
    assert order["status"] == "shipped"
    with pytest.raises(ToolError, match="order object"):
        parse_resilient({}, "ORD-1001")
    with pytest.raises(ToolError, match="did not match"):
        parse_resilient({"order": {"order_id": "ORD-2", "status": "shipped"}}, "ORD-1001")
    with pytest.raises(ToolError, match="missing status"):
        parse_resilient({"order": {"order_id": "ORD-1001"}}, "ORD-1001")
    with pytest.raises(ToolError, match="stale"):
        parse_resilient({"order": {"order_id": "ORD-1001", "status": "shipped", "stale": True}}, "ORD-1001")
    with pytest.raises(ToolError, match="stale"):
        parse_resilient({"order": {"order_id": "ORD-1001", "status": "shipped", "fresh": False}}, "ORD-1001")

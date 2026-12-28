from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient

from traceforge.chaos.app import create_chaos_app
from traceforge.collector.app import create_app
from traceforge.collector.store import Store
from traceforge.config import Settings
from traceforge.sdk.exporter import InMemoryExporter
from traceforge.sdk.tracer import Tracer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def memory_tracer() -> Iterator[tuple[Tracer, InMemoryExporter]]:
    exporter = InMemoryExporter()
    tracer = Tracer(service_name="test", exporter=exporter)
    yield tracer, exporter
    tracer.shutdown()


@pytest.fixture
def collector_client(tmp_path) -> Iterator[TestClient]:
    db = tmp_path / "test.db"
    settings = Settings(
        collector_host="127.0.0.1",
        collector_port=8080,
        chaos_host="127.0.0.1",
        chaos_port=8090,
        database_url=f"sqlite:///{db}",
        collector_url="http://127.0.0.1:8080",
        chaos_url="http://127.0.0.1:8090",
        llm_backend="mock",
        openai_base_url="http://localhost",
        openai_api_key="",
        openai_model="mock",
        data_dir=tmp_path,
        dashboard_dir=tmp_path / "missing-dashboard",
        api_key="",
        retention_hours=0,
        otlp_endpoint="",
    )
    store = Store(settings.database_url)
    app = create_app(settings, store=store)
    with TestClient(app) as client:
        yield client


@pytest.fixture
def chaos_server() -> Iterator[str]:
    port = _free_port()
    app = create_chaos_app(profile="healthy", seed=1)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            response = httpx.get(f"{url}/health", timeout=0.2)
            if response.status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.05)
    else:
        raise RuntimeError("chaos server failed to start")
    yield url
    server.should_exit = True
    thread.join(timeout=2)

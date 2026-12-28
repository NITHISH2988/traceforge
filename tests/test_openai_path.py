"""OpenAI-compatible eval path. Live calls run only when a key is present."""

from __future__ import annotations

import os
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse

from traceforge.agent.runtime import run_agent
from traceforge.eval.metrics import is_correct
from traceforge.llm.factory import build_llm, validate_openai_base_url
from traceforge.llm.openai_compat import OpenAICompatLLM
from traceforge.sdk.exporter import InMemoryExporter
from traceforge.sdk.tracer import Tracer


def _mock_openai_app() -> FastAPI:
    app = FastAPI()

    @app.post("/v1/chat/completions")
    async def chat(payload: dict) -> object:
        text = "Order ORD-1001 is currently shipped."
        if payload.get("stream"):

            async def events():
                yield 'data: {"choices":[{"delta":{"content":"Order ORD-1001 is currently shipped."}}]}\n\n'
                yield "data: [DONE]\n\n"

            return StreamingResponse(events(), media_type="text/event-stream")
        return JSONResponse(
            {
                "choices": [{"message": {"content": text}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8},
            }
        )

    return app


@pytest.fixture
def openai_mock_url() -> str:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    config = uvicorn.Config(_mock_openai_app(), host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/v1"
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            if httpx.get(f"http://127.0.0.1:{port}/docs", timeout=0.2).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.05)
    yield url
    server.should_exit = True
    thread.join(timeout=2)


def test_openai_base_url_rejects_non_http():
    with pytest.raises(ValueError):
        validate_openai_base_url("file:///etc/passwd")
    with pytest.raises(ValueError):
        validate_openai_base_url("https://user:pass@example.com/v1")


def test_openai_compat_client_against_local_mock(openai_mock_url):
    llm = OpenAICompatLLM(base_url=openai_mock_url, api_key="test", model="mock-model")
    result = llm.complete([{"role": "user", "content": "status?"}])
    assert "shipped" in result.text
    streamed = "".join(llm.stream([{"role": "user", "content": "status?"}]))
    assert "shipped" in streamed


def test_eval_path_with_openai_compatible_mock(chaos_server, openai_mock_url, monkeypatch):
    monkeypatch.setenv("TRACEFORGE_LLM", "openai")
    monkeypatch.setenv("OPENAI_BASE_URL", openai_mock_url)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("OPENAI_MODEL", "mock-model")
    httpx.post(f"{chaos_server}/admin/reset", params={"profile": "healthy", "seed": 1})
    tracer = Tracer(service_name="openai-path", exporter=InMemoryExporter())
    result = run_agent(
        "What is the status of order ORD-1001?",
        variant="resilient",
        tracer=tracer,
        llm=build_llm(),
        chaos_url=chaos_server,
    )
    tracer.shutdown()
    assert is_correct(result)


@pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="OPENAI_API_KEY is not set")
def test_live_openai_compatible_eval(chaos_server):
    httpx.post(f"{chaos_server}/admin/reset", params={"profile": "healthy", "seed": 1})
    tracer = Tracer(service_name="openai-live", exporter=InMemoryExporter())
    result = run_agent(
        "What is the status of order ORD-1001?",
        variant="resilient",
        tracer=tracer,
        llm=build_llm(),
        chaos_url=chaos_server,
    )
    tracer.shutdown()
    assert result.answer

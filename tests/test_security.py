from pathlib import Path

from fastapi.testclient import TestClient

from traceforge.collector.app import create_app
from traceforge.collector.store import Store
from traceforge.config import Settings


def test_dashboard_rejects_path_traversal(tmp_path):
    dashboard = tmp_path / "dist"
    dashboard.mkdir()
    (dashboard / "index.html").write_text("ok", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("nope", encoding="utf-8")
    settings = Settings(
        collector_host="127.0.0.1",
        collector_port=8080,
        chaos_host="127.0.0.1",
        chaos_port=8090,
        database_url=f"sqlite:///{tmp_path / 'sec.db'}",
        collector_url="http://127.0.0.1:8080",
        chaos_url="http://127.0.0.1:8090",
        llm_backend="mock",
        openai_base_url="http://localhost",
        openai_api_key="",
        openai_model="mock",
        data_dir=tmp_path,
        dashboard_dir=dashboard,
        api_key="",
        retention_hours=0,
        otlp_endpoint="",
    )
    app = create_app(settings, store=Store(settings.database_url))
    with TestClient(app) as client:
        response = client.get("/../secret.txt")
        assert response.status_code == 200
        assert response.text == "ok"
        assert "nope" not in response.text
    assert Path(secret).read_text(encoding="utf-8") == "nope"

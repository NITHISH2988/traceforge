"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return default if value is None or value == "" else value


@dataclass(frozen=True)
class Settings:
    collector_host: str
    collector_port: int
    chaos_host: str
    chaos_port: int
    database_url: str
    collector_url: str
    chaos_url: str
    llm_backend: str
    openai_base_url: str
    openai_api_key: str
    openai_model: str
    data_dir: Path
    dashboard_dir: Path
    api_key: str
    retention_hours: float
    otlp_endpoint: str

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "traceforge.db"


def load_settings() -> Settings:
    data_dir = Path(_env("TRACEFORGE_DATA_DIR", "data")).resolve()
    dashboard_dir = Path(_env("TRACEFORGE_DASHBOARD_DIR", "dashboard/dist")).resolve()
    collector_host = _env("TRACEFORGE_COLLECTOR_HOST", "127.0.0.1")
    collector_port = int(_env("TRACEFORGE_COLLECTOR_PORT", "8080"))
    chaos_host = _env("TRACEFORGE_CHAOS_HOST", "127.0.0.1")
    chaos_port = int(_env("TRACEFORGE_CHAOS_PORT", "8090"))
    default_db = f"sqlite:///{data_dir / 'traceforge.db'}"
    return Settings(
        collector_host=collector_host,
        collector_port=collector_port,
        chaos_host=chaos_host,
        chaos_port=chaos_port,
        database_url=_env("TRACEFORGE_DATABASE_URL", default_db),
        collector_url=_env("TRACEFORGE_COLLECTOR_URL", f"http://{collector_host}:{collector_port}"),
        chaos_url=_env("TRACEFORGE_CHAOS_URL", f"http://{chaos_host}:{chaos_port}"),
        llm_backend=_env("TRACEFORGE_LLM", "mock"),
        openai_base_url=_env("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        openai_api_key=_env("OPENAI_API_KEY", ""),
        openai_model=_env("OPENAI_MODEL", "gpt-4o-mini"),
        data_dir=data_dir,
        dashboard_dir=dashboard_dir,
        api_key=_env("TRACEFORGE_API_KEY", ""),
        retention_hours=float(_env("TRACEFORGE_RETENTION_HOURS", "168")),
        otlp_endpoint=_env("TRACEFORGE_OTLP_ENDPOINT", ""),
    )

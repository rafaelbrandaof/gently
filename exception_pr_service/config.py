from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ServiceConfig:
    github_repo: str
    default_branch: str = "main"
    cursor_project_path: str | None = None


@dataclass(frozen=True)
class AppConfig:
    loki_base_url: str | None
    grafana_base_url: str | None
    grafana_api_token: str | None
    grafana_datasource_uid: str | None
    loki_query: str
    query_limit: int
    lookback_seconds: int
    poll_interval_seconds: int
    dedupe_window_seconds: int
    request_timeout_seconds: int
    cursor_agent_webhook_url: str | None
    cursor_agent_webhook_token: str | None
    service_map_path: Path
    state_file_path: Path
    dry_run: bool
    http_host: str
    http_port: int

    @staticmethod
    def from_env() -> "AppConfig":
        service_map_path = Path(os.getenv("SERVICE_MAP_PATH", "service_map.json"))
        state_file_path = Path(os.getenv("STATE_FILE_PATH", ".exception_service_state.json"))
        return AppConfig(
            loki_base_url=_none_if_blank(os.getenv("LOKI_BASE_URL")),
            grafana_base_url=_none_if_blank(os.getenv("GRAFANA_BASE_URL")),
            grafana_api_token=_none_if_blank(os.getenv("GRAFANA_API_TOKEN")),
            grafana_datasource_uid=_none_if_blank(os.getenv("GRAFANA_DATASOURCE_UID")),
            loki_query=os.getenv(
                "LOKI_QUERY",
                '{level=~"error|fatal|critical"} |= "exception" or "Exception" or "Traceback"',
            ),
            query_limit=int(os.getenv("LOKI_QUERY_LIMIT", "200")),
            lookback_seconds=int(os.getenv("LOOKBACK_SECONDS", "300")),
            poll_interval_seconds=int(os.getenv("POLL_INTERVAL_SECONDS", "60")),
            dedupe_window_seconds=int(os.getenv("DEDUPE_WINDOW_SECONDS", "3600")),
            request_timeout_seconds=int(os.getenv("REQUEST_TIMEOUT_SECONDS", "20")),
            cursor_agent_webhook_url=_none_if_blank(os.getenv("CURSOR_AGENT_WEBHOOK_URL")),
            cursor_agent_webhook_token=_none_if_blank(os.getenv("CURSOR_AGENT_WEBHOOK_TOKEN")),
            service_map_path=service_map_path,
            state_file_path=state_file_path,
            dry_run=os.getenv("DRY_RUN", "true").lower() in {"1", "true", "yes", "on"},
            http_host=os.getenv("HTTP_HOST", "0.0.0.0"),
            http_port=int(os.getenv("HTTP_PORT", "8080")),
        )

    def validate(self) -> None:
        if not self.loki_base_url and not (
            self.grafana_base_url and self.grafana_datasource_uid
        ):
            raise ValueError(
                "Set LOKI_BASE_URL or GRAFANA_BASE_URL + GRAFANA_DATASOURCE_UID to query logs."
            )
        if self.poll_interval_seconds <= 0:
            raise ValueError("POLL_INTERVAL_SECONDS must be > 0")
        if self.lookback_seconds <= 0:
            raise ValueError("LOOKBACK_SECONDS must be > 0")
        if self.dedupe_window_seconds < 0:
            raise ValueError("DEDUPE_WINDOW_SECONDS cannot be negative")
        if self.http_port <= 0:
            raise ValueError("HTTP_PORT must be > 0")


def load_service_map(path: Path) -> dict[str, ServiceConfig]:
    if not path.exists():
        raise FileNotFoundError(
            f"Service map not found at {path}. Create one from service_map.example.json."
        )
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    default_branch = payload.get("default_branch", "main")
    services = payload.get("services", {})

    normalized: dict[str, ServiceConfig] = {}
    for service_name, service_data in services.items():
        if not isinstance(service_data, dict):
            raise ValueError(f"Invalid service config for {service_name}: expected object")
        github_repo = service_data.get("github_repo")
        if not github_repo:
            raise ValueError(f"service {service_name} is missing github_repo")
        normalized[service_name] = ServiceConfig(
            github_repo=github_repo,
            default_branch=service_data.get("default_branch", default_branch),
            cursor_project_path=service_data.get("cursor_project_path"),
        )
    return normalized


def _none_if_blank(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped if stripped else None

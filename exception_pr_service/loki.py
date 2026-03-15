from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from .config import AppConfig


@dataclass(frozen=True)
class LogEntry:
    timestamp_ns: int
    line: str
    labels: dict[str, str]


class LokiClient:
    def __init__(self, config: AppConfig) -> None:
        self._config = config

    def query_exceptions(self, start_ns: int, end_ns: int) -> list[LogEntry]:
        data = self._query_range(start_ns=start_ns, end_ns=end_ns)
        return _parse_loki_streams(data)

    def _query_range(self, start_ns: int, end_ns: int) -> dict[str, Any]:
        params = urllib.parse.urlencode(
            {
                "query": self._config.loki_query,
                "start": str(start_ns),
                "end": str(end_ns),
                "limit": str(self._config.query_limit),
                "direction": "forward",
            }
        )

        headers = {"Accept": "application/json"}
        if self._config.grafana_api_token:
            headers["Authorization"] = f"Bearer {self._config.grafana_api_token}"

        if self._config.loki_base_url:
            base_url = self._config.loki_base_url.rstrip("/")
            url = f"{base_url}/loki/api/v1/query_range?{params}"
        else:
            grafana = (self._config.grafana_base_url or "").rstrip("/")
            uid = self._config.grafana_datasource_uid
            url = (
                f"{grafana}/api/datasources/proxy/uid/{uid}"
                f"/loki/api/v1/query_range?{params}"
            )

        req = urllib.request.Request(url=url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=self._config.request_timeout_seconds) as response:
            payload = response.read().decode("utf-8")
        decoded: dict[str, Any] = json.loads(payload)
        status = decoded.get("status")
        if status != "success":
            raise RuntimeError(f"Loki query failed: {decoded}")
        return decoded


def _parse_loki_streams(payload: dict[str, Any]) -> list[LogEntry]:
    data = payload.get("data", {})
    result = data.get("result", [])
    entries: list[LogEntry] = []
    for stream_result in result:
        labels = stream_result.get("stream", {})
        values = stream_result.get("values", [])
        for value in values:
            if not isinstance(value, list) or len(value) != 2:
                continue
            raw_ts, line = value
            try:
                timestamp_ns = int(raw_ts)
            except (TypeError, ValueError):
                continue
            entries.append(LogEntry(timestamp_ns=timestamp_ns, line=str(line), labels=labels))
    entries.sort(key=lambda entry: entry.timestamp_ns)
    return entries

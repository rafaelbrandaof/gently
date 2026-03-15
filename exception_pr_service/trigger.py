from __future__ import annotations

import json
import logging
import urllib.request
from dataclasses import asdict, dataclass

from .config import AppConfig, ServiceConfig
from .detector import ExceptionEvent

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TriggerResult:
    submitted: bool
    message: str


class CursorAgentTrigger:
    def __init__(self, config: AppConfig) -> None:
        self._config = config

    def trigger(self, event: ExceptionEvent, service_config: ServiceConfig) -> TriggerResult:
        prompt = self._build_agent_prompt(event=event, service_config=service_config)
        payload = {
            "service": event.service,
            "github_repo": service_config.github_repo,
            "default_branch": service_config.default_branch,
            "cursor_project_path": service_config.cursor_project_path,
            "exception": asdict(event),
            "cursor_prompt": prompt,
        }

        if self._config.dry_run or not self._config.cursor_agent_webhook_url:
            logger.info(
                "DRY_RUN enabled or webhook URL missing. Skipping Cursor trigger for %s (%s).",
                event.service,
                service_config.github_repo,
            )
            logger.info("Suggested Cursor prompt:\n%s", prompt)
            return TriggerResult(submitted=False, message="Skipped (dry-run or no webhook URL)")

        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._config.cursor_agent_webhook_token:
            headers["Authorization"] = f"Bearer {self._config.cursor_agent_webhook_token}"

        req = urllib.request.Request(
            url=self._config.cursor_agent_webhook_url,
            method="POST",
            headers=headers,
            data=body,
        )
        with urllib.request.urlopen(req, timeout=self._config.request_timeout_seconds) as response:
            response.read()
        return TriggerResult(submitted=True, message="Cursor agent trigger submitted")

    def _build_agent_prompt(self, event: ExceptionEvent, service_config: ServiceConfig) -> str:
        stacktrace_snippet = "\n".join(event.stacktrace[:30])
        return (
            "Investigate and fix this production exception.\n\n"
            f"Service: {event.service}\n"
            f"GitHub repo: {service_config.github_repo}\n"
            f"Base branch: {service_config.default_branch}\n"
            f"Cursor project path: {service_config.cursor_project_path or 'not provided'}\n"
            f"Timestamp (ns): {event.timestamp_ns}\n"
            f"Fingerprint: {event.fingerprint}\n\n"
            "Exception message:\n"
            f"{event.message}\n\n"
            "Stacktrace/log lines:\n"
            f"{stacktrace_snippet}\n\n"
            "Required actions:\n"
            "1) Identify root cause in code.\n"
            "2) Implement a robust fix.\n"
            "3) Add/adjust tests to cover the failure.\n"
            "4) Commit, push, and create or update a PR.\n"
            "5) Include a concise explanation of the bug and fix.\n"
        )

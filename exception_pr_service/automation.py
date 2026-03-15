from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from .config import AppConfig, ServiceConfig, load_service_map
from .detector import extract_exception_events
from .loki import LokiClient
from .state import StateStore
from .trigger import CursorAgentTrigger

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CycleSummary:
    queried_logs: int
    detected_exceptions: int
    triggered_agents: int
    skipped_unmapped_services: int
    skipped_deduped: int


class ExceptionAutomationService:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._service_map: dict[str, ServiceConfig] = load_service_map(config.service_map_path)
        self._state = StateStore(config.state_file_path)
        self._loki_client = LokiClient(config)
        self._trigger = CursorAgentTrigger(config)
        self._last_summary: CycleSummary | None = None

    @property
    def last_summary(self) -> CycleSummary | None:
        return self._last_summary

    def run_once(self) -> CycleSummary:
        now_ns = time.time_ns()
        start_ns = self._state.last_cursor_ns
        if start_ns <= 0:
            start_ns = now_ns - (self._config.lookback_seconds * 1_000_000_000)
        if start_ns > now_ns:
            start_ns = now_ns - (self._config.lookback_seconds * 1_000_000_000)

        logger.info("Querying logs from %s to %s", start_ns, now_ns)
        entries = self._loki_client.query_exceptions(start_ns=start_ns, end_ns=now_ns)
        events = extract_exception_events(entries)

        triggered_agents = 0
        skipped_unmapped_services = 0
        skipped_deduped = 0

        for event in events:
            service_config = self._service_map.get(event.service)
            if service_config is None:
                skipped_unmapped_services += 1
                logger.debug("No service mapping for %s, skipping", event.service)
                continue
            if not self._state.should_process(
                fingerprint=event.fingerprint,
                dedupe_window_seconds=self._config.dedupe_window_seconds,
            ):
                skipped_deduped += 1
                continue

            result = self._trigger.trigger(event=event, service_config=service_config)
            if result.submitted or self._config.dry_run:
                self._state.mark_processed(event.fingerprint)
                triggered_agents += 1

        self._state.last_cursor_ns = now_ns
        self._state.persist()

        summary = CycleSummary(
            queried_logs=len(entries),
            detected_exceptions=len(events),
            triggered_agents=triggered_agents,
            skipped_unmapped_services=skipped_unmapped_services,
            skipped_deduped=skipped_deduped,
        )
        self._last_summary = summary
        logger.info("Cycle completed: %s", summary)
        return summary

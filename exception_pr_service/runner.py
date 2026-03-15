from __future__ import annotations

import logging
import threading
import time

from .automation import ExceptionAutomationService
from .config import AppConfig
from .http_api import run_http_server

logger = logging.getLogger(__name__)


def run(config: AppConfig) -> None:
    config.validate()
    service = ExceptionAutomationService(config)

    worker = threading.Thread(
        target=_poll_forever,
        args=(config.poll_interval_seconds, service),
        daemon=True,
        name="exception-poller",
    )
    worker.start()
    run_http_server(host=config.http_host, port=config.http_port, service=service)


def _poll_forever(interval_seconds: int, service: ExceptionAutomationService) -> None:
    while True:
        try:
            service.run_once()
        except Exception:  # pragma: no cover - ensures daemon keeps running
            logger.exception("Polling cycle failed")
        time.sleep(interval_seconds)

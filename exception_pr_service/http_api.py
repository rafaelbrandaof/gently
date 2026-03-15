from __future__ import annotations

import json
import logging
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingMixIn

from .automation import ExceptionAutomationService

logger = logging.getLogger(__name__)


class _ThreadedServer(ThreadingMixIn, ThreadingHTTPServer):
    daemon_threads = True


def run_http_server(host: str, port: int, service: ExceptionAutomationService) -> None:
    server = _ThreadedServer((host, port), _make_handler(service))
    logger.info("HTTP server listening on %s:%s", host, port)
    server.serve_forever()


def _make_handler(service: ExceptionAutomationService) -> type[BaseHTTPRequestHandler]:
    class RequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, payload: dict) -> None:
            encoded = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send_json(HTTPStatus.OK, {"status": "ok"})
                return
            if self.path == "/summary":
                summary = service.last_summary
                if summary is None:
                    self._send_json(HTTPStatus.OK, {"summary": None})
                    return
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "summary": {
                            "queried_logs": summary.queried_logs,
                            "detected_exceptions": summary.detected_exceptions,
                            "triggered_agents": summary.triggered_agents,
                            "skipped_unmapped_services": summary.skipped_unmapped_services,
                            "skipped_deduped": summary.skipped_deduped,
                        }
                    },
                )
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/run-once":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return
            try:
                summary = service.run_once()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "summary": {
                            "queried_logs": summary.queried_logs,
                            "detected_exceptions": summary.detected_exceptions,
                            "triggered_agents": summary.triggered_agents,
                            "skipped_unmapped_services": summary.skipped_unmapped_services,
                            "skipped_deduped": summary.skipped_deduped,
                        },
                    },
                )
            except Exception as exc:  # pragma: no cover - defensive surface for operations
                logger.exception("run-once failed")
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def log_message(self, format: str, *args) -> None:  # noqa: A003
            logger.info("http_api - " + format, *args)

    return RequestHandler

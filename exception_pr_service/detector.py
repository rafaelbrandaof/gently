from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from .loki import LogEntry

EXCEPTION_PATTERN = re.compile(
    r"(traceback \(most recent call last\)|\b[\w.]+(?:error|exception)\b|panic:)",
    re.IGNORECASE,
)
SERVICE_LABEL_PRIORITY = (
    "service",
    "app",
    "application",
    "job",
    "kubernetes_container_name",
    "container",
)


@dataclass(frozen=True)
class ExceptionEvent:
    service: str
    timestamp_ns: int
    message: str
    stacktrace: list[str]
    labels: dict[str, str]
    fingerprint: str


def extract_exception_events(entries: list[LogEntry]) -> list[ExceptionEvent]:
    events: list[ExceptionEvent] = []
    for entry in entries:
        if not _looks_like_exception(entry.line):
            continue
        service = _detect_service(entry)
        message = _sanitize_message(entry.line)
        fingerprint = _fingerprint(service=service, message=message)
        events.append(
            ExceptionEvent(
                service=service,
                timestamp_ns=entry.timestamp_ns,
                message=message,
                stacktrace=_extract_stacktrace(entry.line),
                labels=entry.labels,
                fingerprint=fingerprint,
            )
        )
    return events


def _looks_like_exception(line: str) -> bool:
    return bool(EXCEPTION_PATTERN.search(line))


def _detect_service(entry: LogEntry) -> str:
    for key in SERVICE_LABEL_PRIORITY:
        value = entry.labels.get(key)
        if value:
            return value
    return "unknown-service"


def _sanitize_message(line: str) -> str:
    normalized = " ".join(line.strip().split())
    return normalized[:1000]


def _extract_stacktrace(line: str) -> list[str]:
    # Loki often stores logs as one line with embedded newline characters.
    parts = [segment.strip() for segment in line.split("\\n")]
    return [p for p in parts if p]


def _fingerprint(service: str, message: str) -> str:
    payload = f"{service}:{message.lower()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

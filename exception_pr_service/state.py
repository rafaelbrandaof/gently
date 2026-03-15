from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class StateData:
    last_cursor_ns: int = 0
    fingerprints: dict[str, int] = field(default_factory=dict)


class StateStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._state = self._load()

    @property
    def last_cursor_ns(self) -> int:
        return self._state.last_cursor_ns

    @last_cursor_ns.setter
    def last_cursor_ns(self, value: int) -> None:
        self._state.last_cursor_ns = value

    def should_process(self, fingerprint: str, dedupe_window_seconds: int) -> bool:
        now_ns = time.time_ns()
        last_seen_ns = self._state.fingerprints.get(fingerprint)
        if last_seen_ns is None:
            return True
        age_ns = now_ns - last_seen_ns
        return age_ns > (dedupe_window_seconds * 1_000_000_000)

    def mark_processed(self, fingerprint: str) -> None:
        self._state.fingerprints[fingerprint] = time.time_ns()

    def persist(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        snapshot = {
            "last_cursor_ns": self._state.last_cursor_ns,
            "fingerprints": self._state.fingerprints,
        }
        temp_path = self._path.with_suffix(".tmp")
        temp_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
        temp_path.replace(self._path)

    def _load(self) -> StateData:
        if not self._path.exists():
            return StateData()
        payload = json.loads(self._path.read_text(encoding="utf-8"))
        fingerprints = payload.get("fingerprints") or {}
        if not isinstance(fingerprints, dict):
            fingerprints = {}
        normalized = {str(k): int(v) for k, v in fingerprints.items()}
        return StateData(
            last_cursor_ns=int(payload.get("last_cursor_ns", 0)),
            fingerprints=normalized,
        )

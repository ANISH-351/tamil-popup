"""Remembers which Tamil word the user picked for each input and ranks it first next time."""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from .config import data_dir

log = logging.getLogger(__name__)


def _key(latin: str) -> str:
    return " ".join(latin.lower().split())


class LearningStore:
    """``{latin: {tamil: times_picked}}`` persisted as JSON."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or data_dir() / "learned.json"
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, int]] = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = {k: dict(v) for k, v in raw.items() if isinstance(v, dict)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            log.exception("learned.json is unreadable; starting fresh")

    def ranked(self, latin: str) -> list[str]:
        """Previously picked words for ``latin``, most picked first."""
        with self._lock:
            picks = self._data.get(_key(latin), {})
            return [w for w, _ in sorted(picks.items(), key=lambda kv: -kv[1])]

    def record(self, pairs: list[tuple[str, str]]) -> None:
        """Record (latin, tamil) choices and save once."""
        if not pairs:
            return
        with self._lock:
            for latin, tamil in pairs:
                if not latin.strip() or not tamil.strip():
                    continue
                bucket = self._data.setdefault(_key(latin), {})
                bucket[tamil] = bucket.get(tamil, 0) + 1
            self._save_locked()

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._save_locked()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def _save_locked(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            log.exception("Could not save learned words")

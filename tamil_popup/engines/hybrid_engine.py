"""Online-first engine that silently falls back to the offline rule engine."""
from __future__ import annotations

import threading
import time

from .base import Engine, EngineError


class HybridEngine(Engine):
    """Use ``online`` when it works; otherwise ``offline``.

    After a failure the online engine is skipped for ``retry_after`` seconds so that an
    offline machine does not pay the network timeout on every keystroke.
    """

    name = "hybrid"

    def __init__(self, online: Engine, offline: Engine, retry_after: float = 20.0) -> None:
        self.online = online
        self.offline = offline
        self.retry_after = retry_after
        self._offline_until = 0.0
        self._lock = threading.Lock()

    @property
    def is_online(self) -> bool:
        return time.monotonic() >= self._offline_until

    def suggest(self, text: str) -> list[str]:
        if self.is_online:
            try:
                results = self.online.suggest(text)
                if results:
                    return results
            except EngineError:
                with self._lock:
                    self._offline_until = time.monotonic() + self.retry_after
        return self.offline.suggest(text)


class OnlineOnlyEngine(Engine):
    """Wraps an online engine so failures produce an empty list instead of an exception."""

    name = "google-only"

    def __init__(self, online: Engine) -> None:
        self.online = online
        self.last_error: str | None = None

    def suggest(self, text: str) -> list[str]:
        try:
            self.last_error = None
            return self.online.suggest(text)
        except EngineError as exc:
            self.last_error = str(exc)
            return []

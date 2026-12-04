"""Online suggestions from Google Input Tools (unofficial, key-less endpoint)."""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any

import requests

from .base import Engine, EngineError

ENDPOINT = "https://inputtools.google.com/request"


class GoogleEngine(Engine):
    name = "google"

    def __init__(self, timeout: float = 1.5, num: int = 5, cache_size: int = 2048) -> None:
        self.timeout = timeout
        self.num = num
        self._cache: OrderedDict[str, list[str]] = OrderedDict()
        self._cache_size = cache_size
        self._lock = threading.Lock()
        # Session = connection reuse (keep-alive), which matters a lot for latency.
        self._session = requests.Session()
        self._session.headers["User-Agent"] = "TamilPopup/1.0"

    # -- cache helpers (thread-safe LRU; suggest() is called from a worker pool) --
    def _cache_get(self, key: str) -> list[str] | None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return list(self._cache[key])
        return None

    def _cache_put(self, key: str, value: list[str]) -> None:
        with self._lock:
            self._cache[key] = list(value)
            self._cache.move_to_end(key)
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)

    @staticmethod
    def parse(data: Any) -> list[str]:
        """Parse ``["SUCCESS", [["vanakkam", ["வணக்கம்", ...], [], {...}]]]``."""
        try:
            if data[0] != "SUCCESS":
                raise EngineError(f"Google returned status {data[0]!r}")
            return [str(s) for s in data[1][0][1]]
        except (IndexError, KeyError, TypeError) as exc:
            raise EngineError(f"Unexpected Google reply: {data!r:.200}") from exc

    def warm_up(self) -> None:
        """Open the HTTPS connection ahead of time (TLS handshake dominates the first call).

        Errors are ignored; call it from a background thread.
        """
        try:
            self._session.head(ENDPOINT, timeout=5)
        except requests.RequestException:
            pass

    def suggest(self, text: str) -> list[str]:
        text = text.strip()
        if not text:
            return []
        cached = self._cache_get(text)
        if cached is not None:
            return cached
        params = {
            "text": text,
            "itc": "ta-t-i0-und",
            "num": self.num,
            "cp": 0,
            "cs": 1,
            "ie": "utf-8",
            "oe": "utf-8",
        }
        try:
            # (connect, read) timeouts: allow a slower TCP/TLS connect on a cold
            # connection, but cap the wait for the answer itself at ``self.timeout``.
            resp = self._session.get(ENDPOINT, params=params, timeout=(3.0, self.timeout))
            resp.raise_for_status()
            results = self.parse(resp.json())
        except (requests.RequestException, ValueError) as exc:
            raise EngineError(str(exc)) from exc
        self._cache_put(text, results)
        return results

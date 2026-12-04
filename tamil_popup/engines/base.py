"""Common interface shared by every transliteration engine."""
from __future__ import annotations

from abc import ABC, abstractmethod


class EngineError(Exception):
    """Raised by an engine when it cannot produce suggestions (network down, bad reply, ...)."""


class Engine(ABC):
    """A transliteration engine turns Latin input into ranked Tamil suggestions."""

    #: Short machine-friendly identifier, e.g. ``"google"`` or ``"rules"``.
    name: str = "base"

    @abstractmethod
    def suggest(self, text: str) -> list[str]:
        """Return Tamil suggestions for ``text``, best first. May be empty."""
        raise NotImplementedError

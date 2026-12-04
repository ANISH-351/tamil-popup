"""Pluggable transliteration engines. Every engine implements ``suggest(text) -> list[str]``."""
from __future__ import annotations

from .base import Engine, EngineError
from .dictionary import DictionaryEngine
from .google_engine import GoogleEngine
from .hybrid_engine import HybridEngine, OnlineOnlyEngine
from .rule_engine import RuleEngine

ENGINE_CHOICES: dict[str, str] = {
    "hybrid": "Hybrid (Google, offline fallback)",
    "google": "Google only",
    "offline": "Offline only (rules)",
}


def create_engine(kind: str) -> Engine:
    """Build the transliteration engine selected in settings."""
    if kind == "google":
        return OnlineOnlyEngine(GoogleEngine())
    if kind == "offline":
        return RuleEngine()
    return HybridEngine(GoogleEngine(), RuleEngine())


__all__ = [
    "ENGINE_CHOICES",
    "DictionaryEngine",
    "Engine",
    "EngineError",
    "GoogleEngine",
    "HybridEngine",
    "OnlineOnlyEngine",
    "RuleEngine",
    "create_engine",
]

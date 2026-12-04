"""Tests for the dictionary, Google parser and hybrid fallback (no real network calls)."""
from __future__ import annotations

import pytest

from engines import DictionaryEngine, EngineError, GoogleEngine, HybridEngine, RuleEngine
from engines.base import Engine
from engines.hybrid_engine import OnlineOnlyEngine


class FakeOnline(Engine):
    name = "fake"

    def __init__(self, fail: bool) -> None:
        self.fail = fail
        self.calls = 0

    def suggest(self, text: str) -> list[str]:
        self.calls += 1
        if self.fail:
            raise EngineError("offline")
        return ["ONLINE"]


def test_dictionary_english_and_phrases() -> None:
    d = DictionaryEngine()
    assert len(d) >= 200
    assert d.suggest("hello") == ["வணக்கம்"]
    assert d.suggest("Thank  You") == ["நன்றி"]
    assert d.suggest("water") == ["தண்ணீர்"]
    assert d.suggest("mother") == ["அம்மா"]
    assert d.suggest("xyzzy") == []


def test_google_parse() -> None:
    data = ["SUCCESS", [["vanakkam", ["வணக்கம்", "வனக்கம்"], [], {}]]]
    assert GoogleEngine.parse(data) == ["வணக்கம்", "வனக்கம்"]
    with pytest.raises(EngineError):
        GoogleEngine.parse(["FAILED_TO_PROCESS_REQUEST"])
    with pytest.raises(EngineError):
        GoogleEngine.parse({"weird": True})


def test_hybrid_uses_online_when_available() -> None:
    online = FakeOnline(fail=False)
    assert HybridEngine(online, RuleEngine()).suggest("tamizh") == ["ONLINE"]


def test_hybrid_falls_back_and_backs_off() -> None:
    online = FakeOnline(fail=True)
    hybrid = HybridEngine(online, RuleEngine(), retry_after=60)
    assert hybrid.suggest("tamizh")[0] == "தமிழ்"
    assert not hybrid.is_online
    hybrid.suggest("naan")
    assert online.calls == 1  # second call skipped the network entirely


def test_online_only_returns_empty_on_failure() -> None:
    engine = OnlineOnlyEngine(FakeOnline(fail=True))
    assert engine.suggest("tamizh") == []
    assert engine.last_error

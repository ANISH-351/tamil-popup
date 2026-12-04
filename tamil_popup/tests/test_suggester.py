"""Ranking: learned picks > dictionary > engine; phrases; punctuation."""
from __future__ import annotations

from pathlib import Path

from app.learning import LearningStore
from app.suggester import Suggester
from engines import DictionaryEngine, RuleEngine


def make(tmp_path: Path) -> Suggester:
    return Suggester(RuleEngine(), DictionaryEngine(), LearningStore(tmp_path / "learned.json"))


def test_dictionary_hits_come_first(tmp_path: Path) -> None:
    s = make(tmp_path)
    results = s.suggest("vanakkam")
    assert results[0].text == "வணக்கம்" and results[0].source == "dict"
    assert s.suggest("water")[0].text == "தண்ணீர்"


def test_learned_choice_ranks_first_and_persists(tmp_path: Path) -> None:
    s = make(tmp_path)
    s.learning.record([("thanni", "தன்னி")])
    assert s.suggest("thanni")[0].text == "தன்னி"
    assert s.suggest("thanni")[0].source == "learned"
    reloaded = LearningStore(tmp_path / "learned.json")
    assert reloaded.ranked("THANNI") == ["தன்னி"]
    reloaded.clear()
    assert LearningStore(tmp_path / "learned.json").ranked("thanni") == []


def test_phrase_merges_previous_word(tmp_path: Path) -> None:
    s = make(tmp_path)
    top = s.suggest("you", prev_latin="thank")[0]
    assert top.text == "நன்றி" and top.merge_prev


def test_punctuation_is_kept(tmp_path: Path) -> None:
    s = make(tmp_path)
    assert s.suggest("naan,")[0].text == "நான்,"
    assert s.suggest("(amma)")[0].text == "(அம்மா)"


def test_limit(tmp_path: Path) -> None:
    assert len(make(tmp_path).suggest("vanakkam")) <= 5

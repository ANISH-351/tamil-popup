"""Tests for the offline rule-based Thanglish -> Tamil engine.

Three groups:
* EXACT     - the rule engine's *top* result must match.
* ALTERNATE - Thanglish spelling is ambiguous; the expected word must appear among the
              engine's suggestions (not necessarily first).
* KNOWN_AMBIGUOUS - spellings rules alone cannot recover (e.g. "sapadu" never shows the
              doubled ப்ப or the long vowels of சாப்பாடு). These are marked xfail(strict) so
              they document the limitation; the built-in Thanglish word list and Google cover them.
"""
from __future__ import annotations

import pytest

from engines.dictionary import DictionaryEngine
from engines.rule_engine import RuleEngine, tokenize

engine = RuleEngine()

EXACT: list[tuple[str, str]] = [
    ("tamizh", "தமிழ்"),
    ("thamizh", "தமிழ்"),
    ("nandri", "நன்றி"),
    ("pazham", "பழம்"),
    ("thanni", "தண்ணி"),
    ("thanneer", "தண்ணீர்"),
    ("veedu", "வீடு"),
    ("naan", "நான்"),
    ("thambi", "தம்பி"),
    ("ennai", "என்னை"),
    ("unnai", "உன்னை"),
    ("kannu", "கண்ணு"),
    ("inga", "இங்க"),
    ("singam", "சிங்கம்"),
    ("maram", "மரம்"),
    ("paal", "பால்"),
    ("kaatru", "காற்று"),
    ("vetri", "வெற்றி"),
    ("vandhaan", "வந்தான்"),
    ("intha", "இந்த"),
    ("ulagam", "உலகம்"),
    ("azhagu", "அழகு"),
    ("mozhi", "மொழி"),
    ("puli", "புலி"),
    ("paambu", "பாம்பு"),
    ("neer", "நீர்"),
    ("mazhai", "மழை"),
    ("kaadu", "காடு"),
    ("kanavu", "கனவு"),
    ("nilavu", "நிலவு"),
    ("illai", "இல்லை"),
    ("nalla", "நல்ல"),
    ("pattam", "பட்டம்"),
    ("pachchai", "பச்சை"),
    ("sooriyan", "சூரியன்"),
    ("naai", "நாய்"),
    ("kai", "கை"),
    ("oor", "ஊர்"),
    ("lakshmi", "லக்ஷ்மி"),
    ("theriala", "தெரியல"),
    # Capital letters force long vowels / retroflex consonants:
    ("Eri", "ஏரி"),
    ("kOzhi", "கோழி"),
    ("vEndAm", "வேண்டாம்"),
    ("pOREn", "போறேன்"),
    ("engaL", "எங்கள்"),
    ("manjaL", "மஞ்சள்"),
    ("pookkaL", "பூக்கள்"),
    ("kalyaaNam", "கல்யாணம்"),
    ("Sri", "ஸ்ரி"),
]

ALTERNATE: list[tuple[str, str]] = [
    ("vanakkam", "வணக்கம்"),  # n -> ண not ன
    ("amma", "அம்மா"),  # final a is long
    ("appa", "அப்பா"),
    ("akka", "அக்கா"),
    ("kadhal", "காதல்"),  # first a is long
    ("veedu", "வேடு"),  # "ee" as ஏ
    ("pal", "பல்"),
    ("pal", "பள்"),  # ல/ள ambiguity
    ("mazhai", "மளை"),  # ழ/ள ambiguity
    ("maram", "மறம்"),  # ர/ற ambiguity
]

KNOWN_AMBIGUOUS: list[tuple[str, str, str]] = [
    ("sapadu", "சாப்பாடு", "needs doubled ப்ப and two long vowels that the spelling never shows"),
    ("poren", "போறேன்", "o/e are long and r is ற; type pOREn or rely on Google/word list"),
    ("veetuku", "வீட்டுக்கு", "single t/k typed for doubled ட்ட/க்க"),
    ("pachai", "பச்சை", "single ch typed for doubled ச்ச; type pachchai"),
    ("vendam", "வேண்டாம்", "two unmarked long vowels; type vEndAm"),
]


@pytest.mark.parametrize(("latin", "tamil"), EXACT)
def test_exact(latin: str, tamil: str) -> None:
    assert engine.transliterate(latin) == tamil
    assert engine.suggest(latin)[0] == tamil


@pytest.mark.parametrize(("latin", "tamil"), ALTERNATE)
def test_alternate_present(latin: str, tamil: str) -> None:
    assert tamil in engine.suggest(latin)


@pytest.mark.parametrize(("latin", "tamil", "why"), KNOWN_AMBIGUOUS)
@pytest.mark.xfail(strict=True, reason="Known Thanglish ambiguity - covered by word list / Google")
def test_known_ambiguous(latin: str, tamil: str, why: str) -> None:
    assert tamil in engine.suggest(latin), why


@pytest.mark.parametrize(("latin", "tamil", "why"), KNOWN_AMBIGUOUS)
def test_known_ambiguous_covered_by_word_list(latin: str, tamil: str, why: str) -> None:
    """Common words the rules get wrong are rescued by the built-in Thanglish word list."""
    if latin in ("pachai", "vendam"):
        pytest.skip("not in the built-in word list; Google handles it online")
    assert tamil in DictionaryEngine().suggest(latin)


def test_doubled_consonants_get_pulli() -> None:
    assert engine.transliterate("kk") == "க்க்"
    assert engine.transliterate("akka") == "அக்க"
    assert engine.transliterate("appam") == "அப்பம்"
    assert engine.transliterate("pattu") == "பட்டு"
    assert engine.transliterate("machcham") == "மச்சம்"


def test_word_initial_n_and_t() -> None:
    # ந / த at the start of a word, ன / ட elsewhere
    assert engine.transliterate("nan").startswith("ந")
    assert engine.transliterate("nan").endswith("ன்")
    assert engine.transliterate("tadi") == "தடி"


def test_vowels_standalone() -> None:
    expected = {
        "a": "அ", "aa": "ஆ", "i": "இ", "ii": "ஈ", "ee": "ஈ", "u": "உ", "uu": "ஊ",
        "oo": "ஊ", "e": "எ", "E": "ஏ", "ai": "ஐ", "o": "ஒ", "O": "ஓ", "au": "ஔ",
    }
    for latin, tamil in expected.items():
        assert engine.transliterate(latin) == tamil, latin


def test_vowel_signs_on_ka() -> None:
    expected = {
        "ka": "க", "kaa": "கா", "ki": "கி", "kii": "கீ", "ku": "கு", "kuu": "கூ",
        "ke": "கெ", "kE": "கே", "kai": "கை", "ko": "கொ", "kO": "கோ", "kau": "கௌ", "k": "க்",
    }
    for latin, tamil in expected.items():
        assert engine.transliterate(latin) == tamil, latin


def test_sentence() -> None:
    assert engine.transliterate("naan tamizh") == "நான் தமிழ்"
    assert engine.suggest("naan tamizh") == ["நான் தமிழ்"]


def test_punctuation_and_digits_pass_through() -> None:
    assert engine.transliterate("naan,") == "நான்,"
    assert engine.transliterate("2025") == "2025"


def test_caps_lock_is_ignored() -> None:
    assert engine.transliterate("TAMIZH") == "தமிழ்"


def test_suggest_limits_and_dedupes() -> None:
    results = engine.suggest("vanakkam")
    assert 1 <= len(results) <= 5
    assert len(results) == len(set(results))


def test_empty_input() -> None:
    assert engine.suggest("") == []
    assert engine.suggest("   ") == []
    assert tokenize("") == []

"""Combines learned picks, the built-in dictionary and the transliteration engine."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from engines import DictionaryEngine, Engine, RuleEngine

from .learning import LearningStore

# Split "naan," into ("", "naan", ",") so punctuation survives transliteration.
_EDGE_PUNCT = re.compile(r"^(\W*)(.*?)(\W*)$", re.UNICODE)


@dataclass(frozen=True)
class Suggestion:
    text: str
    source: str  # "learned" | "dict" | "engine"
    #: True when this suggestion covers the previous committed word as well
    #: (a dictionary phrase such as "thank you" / "good morning").
    merge_prev: bool = False


@dataclass
class Suggester:
    engine: Engine
    dictionary: DictionaryEngine
    learning: LearningStore
    limit: int = 5
    _rules: RuleEngine = field(default_factory=RuleEngine)

    @property
    def is_online(self) -> bool:
        return bool(getattr(self.engine, "is_online", self.engine.name != "rules"))

    def warm_up(self) -> None:
        """Pre-open the network connection (call from a worker thread)."""
        online = getattr(self.engine, "online", None)
        if online is not None and hasattr(online, "warm_up"):
            online.warm_up()

    def suggest(self, word: str, prev_latin: str | None = None) -> list[Suggestion]:
        """Full suggestions; may block on the network - call from a worker thread."""
        return self._compose(word, prev_latin, self.engine)

    def quick(self, word: str, prev_latin: str | None = None) -> list[Suggestion]:
        """Offline-only suggestions; fast enough for the UI thread."""
        return self._compose(word, prev_latin, self._rules)

    def _compose(self, word: str, prev_latin: str | None, engine: Engine) -> list[Suggestion]:
        m = _EDGE_PUNCT.match(word.strip())
        if not m or not m.group(2):
            return []
        lead, core, trail = m.groups()

        out: list[Suggestion] = []
        seen: set[str] = set()

        def add(texts: list[str], source: str, merge_prev: bool = False) -> None:
            for t in texts:
                full = f"{lead}{t}{trail}"
                if full not in seen:
                    seen.add(full)
                    out.append(Suggestion(full, source, merge_prev))

        if prev_latin:
            phrase = f"{prev_latin} {core}"
            add(self.learning.ranked(phrase), "learned", merge_prev=True)
            add(self.dictionary.suggest(phrase), "dict", merge_prev=True)
        add(self.learning.ranked(core), "learned")
        add(self.dictionary.suggest(core), "dict")
        add(engine.suggest(core), "engine")
        if not out:  # e.g. Google-only mode while offline: still never lose the input
            add(self._rules.suggest(core), "engine")
        return out[: self.limit]

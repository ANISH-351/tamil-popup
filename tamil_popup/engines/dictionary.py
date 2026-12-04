"""Built-in word list: common English words and a few very common Thanglish spellings.

The JSON file has two sections, ``english`` and ``thanglish``. Values are either a single
Tamil string or a list of strings (best first). Keys are matched case-insensitively and may
contain spaces ("thank you", "good morning").
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .base import Engine


def default_dictionary_path() -> Path:
    """Locate data/en_ta_dictionary.json both from source and inside a PyInstaller bundle."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "data" / "en_ta_dictionary.json"


def normalise_key(text: str) -> str:
    return " ".join(text.lower().split())


class DictionaryEngine(Engine):
    name = "dictionary"

    def __init__(self, path: Path | None = None) -> None:
        self._entries: dict[str, list[str]] = {}
        path = path or default_dictionary_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for section in ("english", "thanglish"):
            for key, value in data.get(section, {}).items():
                values = [value] if isinstance(value, str) else list(value)
                bucket = self._entries.setdefault(normalise_key(key), [])
                bucket.extend(v for v in values if v not in bucket)

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, text: object) -> bool:
        return isinstance(text, str) and normalise_key(text) in self._entries

    def suggest(self, text: str) -> list[str]:
        return list(self._entries.get(normalise_key(text), []))

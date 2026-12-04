"""User settings and data-folder locations (%APPDATA%/TamilPopup)."""
from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

APP_NAME = "TamilPopup"
log = logging.getLogger(__name__)


def data_dir() -> Path:
    """Per-user folder for settings, learned words and the log file."""
    root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    path = root / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource_path(relative: str) -> Path:
    """Path to a bundled read-only resource (works from source and from the PyInstaller exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


@dataclass
class Settings:
    hotkey: str = "Alt+T"  # Qt key-sequence text, e.g. "Ctrl+Alt+T"
    auto_paste: bool = True
    engine: str = "hybrid"  # hybrid | google | offline
    theme: str = "system"  # system | light | dark
    font_size: int = 18  # Tamil suggestion font size in px
    max_suggestions: int = 5

    @classmethod
    def path(cls) -> Path:
        return data_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        try:
            raw = json.loads(cls.path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError):
            log.exception("Could not read settings; using defaults")
            return cls()
        known = {f.name for f in fields(cls)}
        settings = cls(**{k: v for k, v in raw.items() if k in known})
        settings.font_size = max(10, min(40, int(settings.font_size)))
        return settings

    def save(self) -> None:
        tmp = self.path().with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path())  # atomic: never leave a half-written settings file

"""Render the real popup widget to PNGs for the website (light + dark, 2x).

Usage: python tools/screenshot.py <output_dir>
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_SCALE_FACTOR", "2")  # crisp 2x images
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtWidgets import QApplication  # noqa: E402

from app import theme  # noqa: E402
from app.learning import LearningStore  # noqa: E402
from app.popup import Popup, Segment  # noqa: E402
from app.suggester import Suggester, Suggestion  # noqa: E402
from engines import DictionaryEngine, RuleEngine  # noqa: E402

# Mid-sentence state: "naan veetuku " committed, "poren" being typed.
SEGMENTS = [Segment("naan", "நான்", True), Segment("veetuku", "வீட்டுக்கு", True)]
WORD = "poren"
RESULTS = [Suggestion(t, "engine") for t in ["போறேன்", "போரேன்", "போரின்", "பொறேன்", "போர்ன்"]]
RESULTS[0] = Suggestion("போறேன்", "dict")


def render(popup: Popup, palette: theme.Palette, path: Path) -> None:
    popup.apply_theme(palette, 18)
    popup._segments = list(SEGMENTS)
    popup.input.blockSignals(True)
    popup.input.setText(WORD)
    popup.input.blockSignals(False)
    popup._results, popup._results_key = RESULTS, (WORD, SEGMENTS[-1].latin)
    popup._highlight = 0
    popup._render_results()
    popup._render_preview()
    popup.status.setText("online")
    popup.grab().save(str(path))
    print("wrote", path)


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)  # noqa: F841
    suggester = Suggester(RuleEngine(), DictionaryEngine(), LearningStore(out / "_tmp_learned.json"))
    popup = Popup(suggester)
    render(popup, theme.LIGHT, out / "popup-light.png")
    render(popup, theme.DARK, out / "popup-dark.png")
    (out / "_tmp_learned.json").unlink(missing_ok=True)


if __name__ == "__main__":
    main()

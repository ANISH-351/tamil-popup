"""The floating input popup.

Model
-----
The popup holds a list of *committed* words (``Segment``) plus the word currently being
typed in the QLineEdit. Pressing Space commits the current word with the highlighted
suggestion and lets the user keep typing the next word. Enter / a number key / a click
picks a suggestion for the current word and *finishes*: the whole sentence is emitted via
``chosen``.

Suggestions are computed on a worker thread (the Google engine may block for up to the
network timeout), so the UI never freezes. A word committed before its online suggestions
arrived gets an instant offline result and is upgraded in place when the network answers.
"""
from __future__ import annotations

import html
import logging
import time
from dataclasses import dataclass
from itertools import count

from PyQt6.QtCore import QEvent, QObject, QPointF, QRunnable, Qt, QThreadPool, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QGuiApplication, QKeyEvent, QMouseEvent
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from . import theme, winutil
from .suggester import Suggester, Suggestion

log = logging.getLogger(__name__)

SHADOW_MARGIN = 14  # transparent border around the card that holds the drop shadow
CARD_WIDTH = 360
DEBOUNCE_MS = 150
FINISH_DEADLINE_MS = 900  # max wait for pending online results after Enter
MAX_ROWS = 5

ResultKey = tuple[str, str | None]  # (word, previous committed latin)


@dataclass
class Segment:
    latin: str
    tamil: str
    resolved: bool  # False while waiting for online suggestions


class _Bridge(QObject):
    """Carries worker results back to the UI thread (signals are queued across threads)."""

    done = pyqtSignal(int, object, object)  # job id, ResultKey, list[Suggestion]


class _SuggestJob(QRunnable):
    def __init__(self, job_id: int, key: ResultKey, suggester: Suggester, bridge: _Bridge) -> None:
        super().__init__()
        self.job_id, self.key, self.suggester, self.bridge = job_id, key, suggester, bridge

    def run(self) -> None:
        word, prev = self.key
        try:
            results = self.suggester.suggest(word, prev)
        except Exception:  # noqa: BLE001 - never let a worker crash silently
            log.exception("suggest(%r) failed", word)
            results = self.suggester.quick(word, prev)
        self.bridge.done.emit(self.job_id, self.key, results)


class _Row(QFrame):
    clicked = pyqtSignal(int)

    def __init__(self, index: int) -> None:
        super().__init__(objectName="row")
        self.index = index
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(10)
        self.num = QLabel(str(index + 1), objectName="num")
        self.num.setFont(theme.ui_font(11))
        self.word = QLabel(objectName="word")
        self.word.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.tag = QLabel(objectName="tag")
        self.tag.setFont(theme.ui_font(10))
        lay.addWidget(self.num)
        lay.addWidget(self.word, 1)
        lay.addWidget(self.tag)

    def set_flag(self, name: str, value: bool) -> None:
        if self.property(name) != value:
            self.setProperty(name, value)
            self.style().unpolish(self)
            self.style().polish(self)
            for child in (self.num, self.word, self.tag):
                self.style().unpolish(child)
                self.style().polish(child)

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is not None and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.index)


class Popup(QWidget):
    #: Final Tamil text and the (latin, tamil) pairs used, for learning.
    chosen = pyqtSignal(str, object)
    #: Closed without choosing. bool = whether focus should go back to the previous window.
    cancelled = pyqtSignal(bool)

    def __init__(self, suggester: Suggester) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool,
        )
        self.suggester = suggester
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Tamil Popup")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN)
        self.card = QFrame(objectName="card")
        outer.addWidget(self.card)
        shadow = QGraphicsDropShadowEffect(blurRadius=24, offset=QPointF(0, 4))
        shadow.setColor(QColor(0, 0, 0, 70))  # soft, semi-transparent
        self.card.setGraphicsEffect(shadow)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(10, 10, 10, 8)
        lay.setSpacing(6)

        self.preview = QLabel(objectName="preview")
        self.preview.setWordWrap(True)
        self.preview.setTextFormat(Qt.TextFormat.RichText)
        self.preview.hide()
        lay.addWidget(self.preview)

        self.input = QLineEdit(objectName="input")
        self.input.setPlaceholderText("Type Thanglish or English…  e.g. vanakkam")
        self.input.setFont(theme.ui_font(14))
        self.input.textChanged.connect(self._on_text_changed)
        self.input.installEventFilter(self)
        lay.addWidget(self.input)

        self.rows: list[_Row] = []
        rows_box = QVBoxLayout()
        rows_box.setSpacing(1)
        for i in range(MAX_ROWS):
            row = _Row(i)
            row.clicked.connect(self._on_row_clicked)
            row.hide()
            self.rows.append(row)
            rows_box.addWidget(row)
        lay.addLayout(rows_box)

        self.empty = QLabel(objectName="empty")
        self.empty.setFont(theme.ui_font(12))
        lay.addWidget(self.empty)
        lay.addStretch(1)  # the window has a fixed height; spare space goes above the footer

        footer = QHBoxLayout()
        self.hint = QLabel("↵ pick · Space next word · 1–5 choose · Esc close", objectName="hint")
        self.hint.setFont(theme.ui_font(10))
        self.status = QLabel(objectName="status")
        self.status.setFont(theme.ui_font(10))
        footer.addWidget(self.hint, 1)
        footer.addWidget(self.status)
        lay.addLayout(footer)

        self.setFixedWidth(CARD_WIDTH + 2 * SHADOW_MARGIN)

        # --- state
        self._segments: list[Segment] = []
        self._results: list[Suggestion] = []
        self._results_key: ResultKey | None = None
        self._highlight = 0
        self._cache: dict[ResultKey, list[Suggestion]] = {}
        self._segment_jobs: dict[int, Segment] = {}
        self._job_ids = count(1)
        self._finishing = False
        self._closing = False
        self._shown_at = 0.0

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(3)
        self._bridge = _Bridge()
        self._bridge.done.connect(self._on_results)
        self._debounce = QTimer(self, singleShot=True, interval=DEBOUNCE_MS, timeout=self._request_live)
        self._deadline = QTimer(self, singleShot=True, interval=FINISH_DEADLINE_MS, timeout=self._emit_final)
        self._pending_pick: int | None = None
        self._pick_timer = QTimer(
            self, singleShot=True, interval=FINISH_DEADLINE_MS, timeout=self._apply_pending_pick
        )

        self.apply_theme(theme.resolve("system"), 18)

    # ------------------------------------------------------------------ appearance
    def apply_theme(self, palette: theme.Palette, font_px: int) -> None:
        self.setStyleSheet(theme.popup_stylesheet(palette))
        self._subtle = palette.subtle
        tf = theme.tamil_font(font_px)
        for row in self.rows:
            row.word.setFont(tf)
        self.preview.setFont(theme.tamil_font(max(13, font_px - 2)))
        # Fixed height for the full 5 rows so the window never jumps or runs off-screen.
        for row in self.rows:
            row.show()
            row.word.setText("அ")
        self.empty.hide()
        self.preview.show()
        self.preview.setText("அ")
        self.adjustSize()
        self.setFixedHeight(self.sizeHint().height())
        self._render_results()
        self._render_preview()

    # ------------------------------------------------------------------ show / hide
    def prewarm(self) -> None:
        """Show once, invisibly and off-screen, at startup.

        The first show of a translucent window creates the native window, the backing store,
        the shadow effect and loads the Tamil font glyphs - over a second on a cold start.
        Paying that up front keeps every hotkey press well under 100 ms.
        """
        t0 = time.perf_counter()
        self._closing = True  # ignore activation events during the dry run
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowOpacity(0.0)
        self.move(-30000, -30000)
        self.show()
        self.repaint()
        self.hide()
        self.setWindowOpacity(1.0)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        log.debug("popup prewarmed in %.1f ms", (time.perf_counter() - t0) * 1000)

    def open_at_cursor(self) -> None:
        self._shown_at = time.perf_counter()
        self._reset()
        pos = QCursor.pos()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        w, h = self.width(), self.height()
        x = pos.x() + 10 - SHADOW_MARGIN
        y = pos.y() + 14 - SHADOW_MARGIN
        if x + w > geo.right() + SHADOW_MARGIN:
            x = geo.right() + SHADOW_MARGIN - w
        if y + h > geo.bottom() + SHADOW_MARGIN:  # not enough room below: open above the cursor
            y = pos.y() - h + SHADOW_MARGIN - 6
        x = max(x, geo.left() - SHADOW_MARGIN)
        y = max(y, geo.top() - SHADOW_MARGIN)
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()
        winutil.force_foreground(int(self.winId()))
        self.input.setFocus(Qt.FocusReason.PopupFocusReason)
        log.debug("popup shown in %.1f ms", (time.perf_counter() - self._shown_at) * 1000)

    def _reset(self) -> None:
        self._closing = False
        self._finishing = False
        self._deadline.stop()
        self._debounce.stop()
        self._pending_pick = None
        self._pick_timer.stop()
        self._segments.clear()
        self._segment_jobs.clear()
        self._cache.clear()
        self._results, self._results_key, self._highlight = [], None, 0
        self.input.blockSignals(True)
        self.input.clear()
        self.input.blockSignals(False)
        self._render_results()
        self._render_preview()
        self._update_status()

    def _close(self) -> None:
        self._closing = True
        self._debounce.stop()
        self._deadline.stop()
        self._pick_timer.stop()
        self._pending_pick = None
        self.hide()

    def cancel(self, restore_focus: bool = True) -> None:
        if not self.isVisible() or self._closing:
            return
        self._close()
        self.cancelled.emit(restore_focus)

    def changeEvent(self, event: QEvent | None) -> None:
        # Clicking anywhere outside the popup deactivates it -> close without output.
        if (
            event is not None
            and event.type() == QEvent.Type.ActivationChange
            and self.isVisible()
            and not self.isActiveWindow()
            and not self._closing
            and not self._finishing
        ):
            self.cancel(restore_focus=False)
        super().changeEvent(event)

    # ------------------------------------------------------------------ typing
    def _prev_latin(self) -> str | None:
        return self._segments[-1].latin if self._segments else None

    def _current_key(self) -> ResultKey:
        return (self.input.text().strip(), self._prev_latin())

    def _on_text_changed(self, text: str) -> None:
        if " " in text:
            # Space (or pasted text): commit every complete word, keep the tail in the box.
            *done, tail = text.split(" ")
            for word in done:
                if word:
                    self._commit_word(word)
            self.input.blockSignals(True)
            self.input.setText(tail)
            self.input.blockSignals(False)
            self._render_preview()
        self._update_for_current()

    def _update_for_current(self) -> None:
        key = self._current_key()
        self._highlight = 0
        if not key[0]:
            self._debounce.stop()
            self._results, self._results_key = [], None
            self._render_results()
            return
        if key in self._cache:
            self._debounce.stop()
            self._results, self._results_key = self._cache[key], key
            self._render_results()
            return
        self._render_results()  # marks the old list as stale while we wait
        self._debounce.start()

    def _submit(self, key: ResultKey) -> int:
        job_id = next(self._job_ids)
        self._pool.start(_SuggestJob(job_id, key, self.suggester, self._bridge))
        return job_id

    def _request_live(self) -> None:
        key = self._current_key()
        if key[0]:
            self._submit(key)

    def _on_results(self, job_id: int, key: ResultKey, results: list[Suggestion]) -> None:
        if self._closing:
            return
        self._cache[key] = results
        seg = self._segment_jobs.pop(job_id, None)
        if seg is not None and not seg.resolved and seg in self._segments:
            best = next((s for s in results if not s.merge_prev), None)
            if best is not None:
                seg.tamil = best.text
            seg.resolved = True
            self._render_preview()
        if key == self._current_key():
            self._results, self._results_key = results, key
            self._highlight = min(self._highlight, max(0, len(results) - 1))
            self._render_results()
            if self._pending_pick is not None:
                self._apply_pending_pick()
                return
        self._update_status()
        if self._finishing:
            self._maybe_finish()

    # ------------------------------------------------------------------ committing
    def _commit_word(self, word: str, index: int | None = None, from_display: bool = False) -> None:
        """Turn ``word`` into a Segment using the given/highlighted suggestion."""
        prev = self._prev_latin()
        key: ResultKey = (word, prev)
        if from_display or self._results_key == key:
            results = self._results
        else:
            results = self._cache.get(key, [])
        if results:
            idx = self._highlight if index is None else index
            choice = results[max(0, min(idx, len(results) - 1))]
            if choice.merge_prev and self._segments:
                first = self._segments.pop()
                word = f"{first.latin} {word}"
            self._segments.append(Segment(word, choice.text, resolved=True))
            return
        # No suggestions yet: use an instant offline guess and upgrade it when online results land.
        quick = next((s.text for s in self.suggester.quick(word, prev) if not s.merge_prev), word)
        seg = Segment(word, quick, resolved=False)
        self._segments.append(seg)
        self._segment_jobs[self._submit(key)] = seg

    def _apply_pending_pick(self) -> None:
        """Apply a number-key pick made before suggestions arrived (or on the deadline)."""
        idx, self._pending_pick = self._pending_pick, None
        self._pick_timer.stop()
        if idx is None or self._closing:
            return
        if not self._results:  # deadline hit with nothing from the network: use offline results
            key = self._current_key()
            self._results, self._results_key = self.suggester.quick(*key), key
        if not self._results:
            return
        self._finish(min(idx, len(self._results) - 1), from_display=True)

    def _finish(self, index: int | None = None, from_display: bool = False) -> None:
        word = self.input.text().strip()
        if word:
            self._commit_word(word, index, from_display)
            self.input.blockSignals(True)
            self.input.clear()
            self.input.blockSignals(False)
            self._results, self._results_key = [], None
            self._render_results()
            self._render_preview()
        if not self._segments:
            self.cancel(restore_focus=True)
            return
        self._finishing = True
        self._maybe_finish()
        if self._finishing:
            self.status.setText("…")
            self._deadline.start()

    def _maybe_finish(self) -> None:
        if all(s.resolved for s in self._segments):
            self._emit_final()

    def _emit_final(self) -> None:
        if not self._finishing:
            return
        self._finishing = False
        text = " ".join(s.tamil for s in self._segments)
        pairs = [(s.latin, s.tamil) for s in self._segments]
        self._close()
        self.chosen.emit(text, pairs)

    # ------------------------------------------------------------------ keys & mouse
    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        if obj is self.input and event is not None and event.type() == QEvent.Type.KeyPress:
            assert isinstance(event, QKeyEvent)
            if self._finishing or self._pending_pick is not None:
                if event.key() == Qt.Key.Key_Escape:
                    self.cancel(restore_focus=True)
                return True  # waiting for results; ignore further typing
            return self._handle_key(event)
        return super().eventFilter(obj, event)

    def _handle_key(self, event: QKeyEvent) -> bool:
        key = event.key()
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        visible = len(self._results)
        if key == Qt.Key.Key_Escape:
            self.cancel(restore_focus=True)
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._finish()
            return True
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_Tab) and visible:
            step = -1 if key == Qt.Key.Key_Up else 1
            self._highlight = (self._highlight + step) % visible
            self._render_results()
            return True
        word = self.input.text().strip()
        if (
            Qt.Key.Key_1 <= key <= Qt.Key.Key_5
            and mods == Qt.KeyboardModifier.NoModifier
            and word
            and word[-1].isalpha()  # "2025" etc. can still be typed as digits
        ):
            idx = key - Qt.Key.Key_1
            if idx < visible:
                self._finish(idx, from_display=True)
            elif not visible:
                # Suggestions still loading: remember the pick and apply it when they land.
                self._pending_pick = idx
                self._debounce.stop()
                self._submit(self._current_key())
                self._pick_timer.start()
                self.status.setText("…")
            return True  # a number key never ends up as a typed digit here
        if key == Qt.Key.Key_Backspace and not self.input.text() and self._segments:
            # Re-open the last committed word for editing.
            seg = self._segments.pop()
            self.input.blockSignals(True)
            self.input.setText(seg.latin)
            self.input.blockSignals(False)
            self._render_preview()
            self._update_for_current()
            return True
        return False

    def _on_row_clicked(self, index: int) -> None:
        if index < len(self._results) and self.input.text().strip():
            self._finish(index, from_display=True)

    # ------------------------------------------------------------------ rendering
    def _render_results(self) -> None:
        stale = self._results_key is not None and self._results_key != self._current_key()
        for i, row in enumerate(self.rows):
            if i < len(self._results):
                s = self._results[i]
                row.word.setText(s.text)
                row.tag.setText({"learned": "★", "dict": "dict"}.get(s.source, ""))
                row.set_flag("hl", i == self._highlight)
                row.set_flag("stale", stale)
                row.show()
            else:
                row.hide()
        has_text = bool(self.input.text().strip())
        if self._results:
            self.empty.hide()
        else:
            self.empty.setText("Looking up…" if has_text else "Start typing — Space moves to the next word")
            self.empty.show()

    def _render_preview(self) -> None:
        if not self._segments:
            self.preview.hide()
            return
        parts = []
        for s in self._segments:
            t = html.escape(s.tamil)
            parts.append(t if s.resolved else f'<span style="color:{self._subtle}">{t}</span>')
        self.preview.setText(" ".join(parts))
        self.preview.show()

    def _update_status(self) -> None:
        self.status.setText("online" if self.suggester.is_online else "offline")

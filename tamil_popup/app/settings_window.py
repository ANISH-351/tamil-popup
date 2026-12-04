"""Settings dialog."""
from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from engines import ENGINE_CHOICES

from . import autostart, theme
from .config import Settings
from .hotkey import HotkeyError, parse_hotkey

THEMES = {"system": "Follow Windows", "light": "Light", "dark": "Dark"}


class SettingsWindow(QDialog):
    def __init__(
        self,
        settings: Settings,
        on_apply: Callable[[Settings], str | None],
        on_clear_learned: Callable[[], int],
        parent: QWidget | None = None,
    ) -> None:
        """``on_apply`` returns an error message, or None on success."""
        super().__init__(parent)
        self.setWindowTitle("Tamil Popup — Settings")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(420)
        self._on_apply = on_apply
        self._on_clear_learned = on_clear_learned
        self._settings = settings

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)

        self.hotkey = QKeySequenceEdit()
        self.hotkey.setMaximumSequenceLength(1)
        self.hotkey.setClearButtonEnabled(True)
        form.addRow("Hotkey", self.hotkey)

        self.auto_paste = QCheckBox("Paste into the previous app automatically")
        form.addRow("Auto-paste", self.auto_paste)

        self.engine = QComboBox()
        for key, label in ENGINE_CHOICES.items():
            self.engine.addItem(label, key)
        form.addRow("Engine", self.engine)

        self.theme = QComboBox()
        for key, label in THEMES.items():
            self.theme.addItem(label, key)
        form.addRow("Theme", self.theme)

        self.font_size = QSpinBox()
        self.font_size.setRange(12, 32)
        self.font_size.setSuffix(" px")
        form.addRow("Tamil font size", self.font_size)

        self.autostart = QCheckBox("Start Tamil Popup when I sign in")
        form.addRow("Start with Windows", self.autostart)

        clear_row = QHBoxLayout()
        self.clear_btn = QPushButton("Clear learned words")
        self.clear_btn.clicked.connect(self._clear)
        self.learned_info = QLabel()
        clear_row.addWidget(self.clear_btn)
        clear_row.addWidget(self.learned_info, 1)
        form.addRow("Personalisation", clear_row)

        sample = QLabel("தமிழ் — வணக்கம் நன்றி")
        sample.setFont(theme.tamil_font(18))
        self.font_size.valueChanged.connect(lambda px: sample.setFont(theme.tamil_font(px)))
        form.addRow("Preview", sample)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addWidget(buttons)

    def load(self, settings: Settings, learned_count: int) -> None:
        self._settings = settings
        self.hotkey.setKeySequence(QKeySequence(settings.hotkey))
        self.auto_paste.setChecked(settings.auto_paste)
        self.engine.setCurrentIndex(max(0, self.engine.findData(settings.engine)))
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.theme)))
        self.font_size.setValue(settings.font_size)
        self.autostart.setChecked(autostart.is_enabled())
        self.learned_info.setText(f"{learned_count} word(s) learned")

    def _clear(self) -> None:
        if QMessageBox.question(self, "Clear learned words", "Forget all the words you picked before?") \
                == QMessageBox.StandardButton.Yes:
            self._on_clear_learned()
            self.learned_info.setText("0 word(s) learned")

    def _save(self) -> None:
        seq = self.hotkey.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        if not seq:
            QMessageBox.warning(self, "Hotkey", "Please choose a hotkey.")
            return
        try:
            parse_hotkey(seq)
        except HotkeyError as exc:
            QMessageBox.warning(self, "Hotkey", str(exc))
            return
        new = Settings(
            hotkey=seq,
            auto_paste=self.auto_paste.isChecked(),
            engine=str(self.engine.currentData()),
            theme=str(self.theme.currentData()),
            font_size=self.font_size.value(),
            max_suggestions=self._settings.max_suggestions,
        )
        try:
            autostart.set_enabled(self.autostart.isChecked())
        except OSError as exc:
            QMessageBox.warning(self, "Start with Windows", f"Could not update the Run key: {exc}")
        error = self._on_apply(new)
        if error:
            QMessageBox.warning(self, "Settings", error)
            return
        self.accept()

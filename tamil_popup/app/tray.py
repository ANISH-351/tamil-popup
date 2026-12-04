"""Tray icon and the controller that wires hotkey -> popup -> paste together."""
from __future__ import annotations

import logging
import os
import threading

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QAction, QGuiApplication, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from engines import DictionaryEngine, create_engine

from . import autostart, theme, winutil
from .config import Settings, resource_path
from .hotkey import HotkeyError, HotkeyManager
from .learning import LearningStore
from .paster import Outcome, Paster, PasteResult
from .popup import Popup
from .settings_window import SettingsWindow
from .suggester import Suggester
from .toast import Toast

log = logging.getLogger(__name__)


class TrayApp(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.settings = Settings.load()
        self.learning = LearningStore()
        self.suggester = Suggester(
            engine=create_engine(self.settings.engine),
            dictionary=DictionaryEngine(),
            learning=self.learning,
            limit=self.settings.max_suggestions,
        )
        self.paster = Paster()
        self.toast = Toast()
        self.popup = Popup(self.suggester)
        self.popup.chosen.connect(self._on_chosen)
        self.popup.cancelled.connect(self._on_cancelled)
        self._settings_window: SettingsWindow | None = None
        self._target: int | None = None
        self._own_pid = os.getpid()

        # The window the user last worked in (not us, not the taskbar). Lets "Show popup"
        # from the tray menu still paste into the right app.
        self._last_real_window: int | None = None
        self._fg_poll = QTimer(self, interval=400, timeout=self._poll_foreground)
        self._fg_poll.start()

        icon = QIcon(str(resource_path("assets/icon.ico")))
        self.app.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.activated.connect(self._on_tray_activated)
        self._build_menu()

        self.hotkeys = HotkeyManager()
        self.hotkeys.activated.connect(self.show_popup)
        self._register_hotkey(self.settings.hotkey)

        self._apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _s: self._apply_theme())

        self.tray.show()
        self._warm_up()
        QTimer.singleShot(0, self.popup.prewarm)

    # ------------------------------------------------------------------ setup
    def _build_menu(self) -> None:
        menu = QMenu()
        menu.addAction("Show popup", self._show_from_tray)
        menu.addAction("Settings…", self.open_settings)
        self.autostart_action = QAction("Start with Windows", menu, checkable=True)
        self.autostart_action.setChecked(autostart.is_enabled())
        self.autostart_action.toggled.connect(self._toggle_autostart)
        menu.addAction(self.autostart_action)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        menu.aboutToShow.connect(lambda: self.autostart_action.setChecked(autostart.is_enabled()))
        self.tray.setContextMenu(menu)
        self._menu = menu  # keep a reference

    def _register_hotkey(self, text: str) -> str | None:
        try:
            self.hotkeys.register(text)
        except HotkeyError as exc:
            log.warning("Hotkey %s failed: %s", text, exc)
            self.tray.setToolTip("Tamil Popup — hotkey unavailable")
            if self.tray.isVisible():
                self.tray.showMessage("Tamil Popup", f"Hotkey problem: {exc}", QSystemTrayIcon.MessageIcon.Warning)
            return str(exc)
        self.tray.setToolTip(f"Tamil Popup — press {text}")
        log.info("Hotkey %s registered via %s", text, self.hotkeys.backend)
        return None

    def _apply_theme(self) -> None:
        theme.apply_app_scheme(self.settings.theme)
        palette = theme.resolve(self.settings.theme)
        self.popup.apply_theme(palette, self.settings.font_size)
        self.toast.apply_theme(palette)

    def _warm_up(self) -> None:
        threading.Thread(target=self.suggester.warm_up, name="warmup", daemon=True).start()

    # ------------------------------------------------------------------ popup flow
    def _poll_foreground(self) -> None:
        hwnd = winutil.foreground_window()
        if winutil.is_paste_target(hwnd, self._own_pid):
            self._last_real_window = hwnd

    def show_popup(self) -> None:
        fg = winutil.foreground_window()
        if self.popup.isVisible() and fg == int(self.popup.winId()):
            return  # already open and focused
        self._target = fg if winutil.is_paste_target(fg, self._own_pid) else self._last_real_window
        self.popup.open_at_cursor()
        self._warm_up()

    def _show_from_tray(self) -> None:
        # Give the tray menu a moment to close so it doesn't steal the popup's focus.
        QTimer.singleShot(120, self.show_popup)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._show_from_tray()

    def _on_chosen(self, text: str, pairs: list[tuple[str, str]]) -> None:
        log.info("chosen %r", text)
        self.paster.deliver(text, self._target, self.settings.auto_paste, self._on_delivered)
        # Learning is saved after the paste has been scheduled so it never delays it.
        QTimer.singleShot(0, lambda: self.learning.record(pairs))

    def _on_delivered(self, result: PasteResult) -> None:
        messages = {
            Outcome.PASTED: None,
            Outcome.COPIED: "Copied ✓",
            Outcome.NO_TARGET: "Copied ✓ — press Ctrl+V to paste",
            Outcome.ELEVATED: "Copied ✓ — that app runs as admin, press Ctrl+V",
            Outcome.FAILED: "Copied ✓ — press Ctrl+V to paste",
        }
        msg = messages[result.outcome]
        if msg:
            self.toast.show_message(msg)

    def _on_cancelled(self, restore_focus: bool) -> None:
        if restore_focus and self._target and winutil.is_window(self._target):
            winutil.force_foreground(self._target)

    # ------------------------------------------------------------------ settings
    def open_settings(self) -> None:
        if self._settings_window is None:
            self._settings_window = SettingsWindow(self.settings, self.apply_settings, self._clear_learned)
        self._settings_window.load(self.settings, len(self.learning))
        self._settings_window.show()
        self._settings_window.raise_()
        self._settings_window.activateWindow()

    def apply_settings(self, new: Settings) -> str | None:
        old = self.settings
        if new.hotkey != old.hotkey:
            error = self._register_hotkey(new.hotkey)
            if error:
                self._register_hotkey(old.hotkey)  # keep the old one working
                return f"Could not use {new.hotkey}: {error}"
        if new.engine != old.engine:
            self.suggester.engine = create_engine(new.engine)
            self._warm_up()
        self.settings = new
        self.suggester.limit = new.max_suggestions
        self.settings.save()
        self._apply_theme()
        self.autostart_action.blockSignals(True)
        self.autostart_action.setChecked(autostart.is_enabled())
        self.autostart_action.blockSignals(False)
        return None

    def _clear_learned(self) -> int:
        n = len(self.learning)
        self.learning.clear()
        return n

    def _toggle_autostart(self, enabled: bool) -> None:
        try:
            autostart.set_enabled(enabled)
        except OSError as exc:
            self.tray.showMessage("Tamil Popup", f"Could not change autostart: {exc}")

    def quit(self) -> None:
        self.hotkeys.unregister()
        self.tray.hide()
        self.app.quit()

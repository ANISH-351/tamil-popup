"""Copy the chosen Tamil text and paste it into the window that was active before the popup."""
from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

import pyperclip
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from . import winutil

log = logging.getLogger(__name__)

# Time for the target window to actually receive focus before we send Ctrl+V.
PASTE_DELAY_MS = 60


class Outcome(Enum):
    PASTED = "pasted"
    COPIED = "copied"  # auto-paste off
    NO_TARGET = "no_target"  # popup opened from the tray / target closed
    ELEVATED = "elevated"  # target runs as admin, we don't -> UIPI blocks SendInput
    FAILED = "failed"


@dataclass
class PasteResult:
    outcome: Outcome
    text: str


def copy_to_clipboard(text: str) -> None:
    try:
        pyperclip.copy(text)
    except pyperclip.PyperclipException:
        log.exception("pyperclip failed; falling back to Qt clipboard")
        QApplication.clipboard().setText(text)


class Paster:
    def __init__(self) -> None:
        self._own_pid = os.getpid()
        self._self_elevated = winutil.current_process_elevated()

    def deliver(
        self, text: str, target: int | None, auto_paste: bool, done: Callable[[PasteResult], None]
    ) -> None:
        copy_to_clipboard(text)
        if not auto_paste:
            if target and winutil.is_window(target):
                winutil.force_foreground(target)
            done(PasteResult(Outcome.COPIED, text))
            return
        if not winutil.is_paste_target(target, self._own_pid):
            done(PasteResult(Outcome.NO_TARGET, text))
            return
        assert target is not None
        winutil.force_foreground(target)
        if not self._self_elevated and winutil.is_window_elevated(target):
            log.info("Target window is elevated; copy only")
            done(PasteResult(Outcome.ELEVATED, text))
            return

        def send() -> None:
            ok = winutil.send_ctrl_v()
            done(PasteResult(Outcome.PASTED if ok else Outcome.FAILED, text))

        QTimer.singleShot(PASTE_DELAY_MS, send)

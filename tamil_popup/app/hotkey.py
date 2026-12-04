"""System-wide hotkey.

Primary mechanism: Win32 ``RegisterHotKey`` on a small background thread that runs its own
message loop. It needs no keyboard hook, is ignored by anti-cheat/AV heuristics, and Windows
grants the receiving process the right to take the foreground - exactly what the popup needs.
Fallback: the ``keyboard`` package's low-level hook, used only if RegisterHotKey fails
(e.g. another program already owns the combination).
"""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes

from PyQt6.QtCore import QObject, pyqtSignal

from .winutil import kernel32, user32

log = logging.getLogger(__name__)

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012

_MODS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT,
         "meta": MOD_WIN, "win": MOD_WIN}
_NAMED_VK = {
    "space": 0x20, "tab": 0x09, "insert": 0x2D, "ins": 0x2D, "home": 0x24, "end": 0x23,
    "pgup": 0x21, "pageup": 0x21, "pgdown": 0x22, "pagedown": 0x22, "pause": 0x13,
    "`": 0xC0, ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF,
    "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


class HotkeyError(ValueError):
    pass


def parse_hotkey(text: str) -> tuple[int, int]:
    """Parse Qt-style text such as ``"Ctrl+Alt+T"`` into (modifier flags, virtual-key code)."""
    parts = [p.strip() for p in text.replace(" ", "").split("+")]
    # "Ctrl++" style (plus key) is not supported; keep it simple
    if not parts or not parts[-1]:
        raise HotkeyError(f"Invalid hotkey: {text!r}")
    *mod_names, key = parts
    mods = 0
    for name in mod_names:
        if name.lower() not in _MODS:
            raise HotkeyError(f"Unknown modifier {name!r}")
        mods |= _MODS[name.lower()]
    k = key.lower()
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())
    elif k.startswith("f") and k[1:].isdigit() and 1 <= int(k[1:]) <= 24:
        vk = 0x70 + int(k[1:]) - 1
    elif k in _NAMED_VK:
        vk = _NAMED_VK[k]
    else:
        raise HotkeyError(f"Unsupported key {key!r}")
    if not mods and not (0x70 <= vk <= 0x87):
        raise HotkeyError("Use at least one modifier (Ctrl, Alt, Shift or Win) unless it's an F-key")
    return mods, vk


class HotkeyManager(QObject):
    """Emits ``activated`` (on the Qt main thread) whenever the global hotkey is pressed."""

    activated = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._kb_handle: object | None = None
        self.backend = "none"

    def register(self, text: str) -> None:
        """(Re)register the hotkey. Raises HotkeyError if neither backend accepts it."""
        mods, vk = parse_hotkey(text)
        self.unregister()
        if self._start_win32(mods, vk):
            self.backend = "RegisterHotKey"
            return
        try:
            import keyboard  # optional fallback

            self._kb_handle = keyboard.add_hotkey(text.lower().replace("meta", "windows"),
                                                  self.activated.emit, suppress=True)
            self.backend = "keyboard-hook"
            log.info("Hotkey %s registered via keyboard hook fallback", text)
        except Exception as exc:  # noqa: BLE001 - surface any backend failure to the user
            raise HotkeyError(f"{text} is already in use by another program") from exc

    def unregister(self) -> None:
        if self._thread is not None and self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(timeout=1)
        self._thread, self._thread_id = None, 0
        if self._kb_handle is not None:
            try:
                import keyboard

                keyboard.remove_hotkey(self._kb_handle)
            except Exception:  # noqa: BLE001
                pass
            self._kb_handle = None
        self.backend = "none"

    def _start_win32(self, mods: int, vk: int) -> bool:
        ready = threading.Event()
        result: dict[str, int | bool] = {}

        def loop() -> None:
            # RegisterHotKey binds to the calling thread's message queue, so the
            # registration and the GetMessage loop must live on the same thread.
            result["tid"] = kernel32.GetCurrentThreadId()
            ok = bool(user32.RegisterHotKey(None, 1, mods | MOD_NOREPEAT, vk))
            result["ok"] = ok
            ready.set()
            if not ok:
                return
            msg = wintypes.MSG()
            try:
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == WM_HOTKEY:
                        self.activated.emit()  # queued to the main thread by Qt
            finally:
                user32.UnregisterHotKey(None, 1)

        thread = threading.Thread(target=loop, name="hotkey", daemon=True)
        thread.start()
        ready.wait(2)
        if not result.get("ok"):
            log.warning("RegisterHotKey failed (mods=%#x vk=%#x)", mods, vk)
            return False
        self._thread, self._thread_id = thread, int(result["tid"])
        return True

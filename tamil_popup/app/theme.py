"""Light/dark palettes, Tamil-friendly fonts and the shared stylesheet."""
from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QGuiApplication

TAMIL_FONTS = ["Nirmala UI", "Latha", "Vijaya", "Segoe UI"]
UI_FONTS = ["Segoe UI", "Nirmala UI"]


@dataclass(frozen=True)
class Palette:
    dark: bool
    bg: str
    border: str
    text: str
    subtle: str
    input_bg: str
    accent: str
    highlight: str
    chip: str


LIGHT = Palette(False, "#ffffff", "#dcdfe4", "#1f2328", "#6b7280", "#f3f4f6", "#2563eb", "#e8efff", "#eef0f3")
DARK = Palette(True, "#1f2023", "#3a3c41", "#e8eaed", "#9aa0a6", "#2a2b2f", "#8ab4f8", "#2c3a55", "#2f3136")


def system_is_dark() -> bool:
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def resolve(theme: str) -> Palette:
    if theme == "dark":
        return DARK
    if theme == "light":
        return LIGHT
    return DARK if system_is_dark() else LIGHT


def apply_app_scheme(theme: str) -> None:
    """Make standard Qt widgets (settings window, tray menu) follow the chosen theme."""
    scheme = {"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}.get(theme, Qt.ColorScheme.Unknown)
    QGuiApplication.styleHints().setColorScheme(scheme)


def tamil_font(px: int) -> QFont:
    f = QFont()
    f.setFamilies(TAMIL_FONTS)
    f.setPixelSize(px)
    return f


def ui_font(px: int) -> QFont:
    f = QFont()
    f.setFamilies(UI_FONTS)
    f.setPixelSize(px)
    return f


def popup_stylesheet(p: Palette) -> str:
    return f"""
    #card {{
        background: {p.bg};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}
    QLineEdit#input {{
        background: {p.input_bg};
        color: {p.text};
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 7px 10px;
        selection-background-color: {p.accent};
    }}
    QLineEdit#input:focus {{ border: 1px solid {p.accent}; }}
    #preview {{ color: {p.text}; padding: 2px 4px; }}
    #row {{ border-radius: 8px; }}
    #row[hl="true"] {{ background: {p.highlight}; }}
    #row[stale="true"] QLabel {{ color: {p.subtle}; }}
    #num {{
        color: {p.subtle};
        background: {p.chip};
        border-radius: 5px;
        min-width: 20px; max-width: 20px;
        min-height: 20px; max-height: 20px;
        qproperty-alignment: AlignCenter;
    }}
    #row[hl="true"] #num {{ background: {p.accent}; color: {p.bg}; }}
    #word {{ color: {p.text}; }}
    #tag, #hint, #status {{ color: {p.subtle}; }}
    #empty {{ color: {p.subtle}; padding: 6px 4px; }}
    """


def toast_stylesheet(p: Palette) -> str:
    return f"""
    #toast {{
        background: {p.bg}; color: {p.text};
        border: 1px solid {p.border}; border-radius: 10px;
        padding: 8px 14px;
    }}
    """

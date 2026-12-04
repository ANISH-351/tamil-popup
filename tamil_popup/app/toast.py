"""A tiny non-activating notification shown near the cursor ("Copied")."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QPropertyAnimation, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QGuiApplication
from PyQt6.QtWidgets import QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QWidget

from . import theme


class Toast(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        self.label = QLabel(objectName="toast")
        self.label.setFont(theme.tamil_font(14))
        shadow = QGraphicsDropShadowEffect(blurRadius=18, offset=QPointF(0, 3))
        shadow.setColor(QColor(0, 0, 0, 70))  # soft, semi-transparent
        self.label.setGraphicsEffect(shadow)
        layout.addWidget(self.label)
        self._hide_timer = QTimer(self, singleShot=True, timeout=self._fade_out)
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.finished.connect(self._after_anim)

    def apply_theme(self, p: theme.Palette) -> None:
        self.setStyleSheet(theme.toast_stylesheet(p))

    def show_message(self, text: str, ms: int = 1600) -> None:
        self._anim.stop()
        self.label.setText(text)
        self.adjustSize()
        pos = QCursor.pos()
        screen = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        geo = screen.availableGeometry()
        x = min(max(pos.x() + 12, geo.left()), geo.right() - self.width())
        y = min(max(pos.y() + 16, geo.top()), geo.bottom() - self.height())
        self.move(x, y)
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self._hide_timer.start(ms)

    def _fade_out(self) -> None:
        self._anim.setDuration(250)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.start()

    def _after_anim(self) -> None:
        if self.windowOpacity() < 0.05:
            self.hide()

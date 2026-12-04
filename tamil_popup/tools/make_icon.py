"""Generate assets/icon.ico (a rounded tile with the Tamil letter த).

Run once: ``python tools/make_icon.py`` (needs PyQt6 and Pillow).
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath

ROOT = Path(__file__).resolve().parent.parent


def render(size: int = 256) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor("#ff7a45"))
    grad.setColorAt(1, QColor("#d9363e"))
    path = QPainterPath()
    m = size * 0.04
    path.addRoundedRect(QRectF(m, m, size - 2 * m, size - 2 * m), size * 0.22, size * 0.22)
    p.fillPath(path, grad)
    font = QFont()
    font.setFamilies(["Nirmala UI", "Latha"])
    font.setPixelSize(int(size * 0.62))
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor("white"))
    p.drawText(QRectF(0, -size * 0.02, size, size), Qt.AlignmentFlag.AlignCenter, "த")
    p.end()
    return img


def main() -> None:
    app = QGuiApplication(sys.argv)  # noqa: F841 - fonts need a GUI application
    png = ROOT / "assets" / "icon_256.png"
    png.parent.mkdir(exist_ok=True)
    render().save(str(png))
    Image.open(png).save(
        ROOT / "assets" / "icon.ico", sizes=[(16, 16), (20, 20), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)]
    )
    print("wrote", ROOT / "assets" / "icon.ico")


if __name__ == "__main__":
    main()

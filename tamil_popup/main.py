"""Tamil Popup - type Thanglish/English in a hotkey popup, paste Tamil anywhere."""
from __future__ import annotations

import ctypes
import logging
import sys
from logging.handlers import RotatingFileHandler

from PyQt6.QtWidgets import QApplication, QMessageBox

from app.config import APP_NAME, data_dir
from app.tray import TrayApp
from app.winutil import acquire_single_instance


def setup_logging() -> None:
    handler = RotatingFileHandler(data_dir() / "app.log", maxBytes=512_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if "--debug" in sys.argv else logging.INFO)
    root.addHandler(handler)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    def excepthook(exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
        logging.getLogger(APP_NAME).critical("Unhandled exception", exc_info=(exc_type, exc, tb))

    sys.excepthook = excepthook


def main() -> int:
    setup_logging()
    # Own taskbar/tray identity instead of "python.exe".
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TamilPopup.App")

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)  # closing Settings must not quit the tray app

    if not acquire_single_instance(APP_NAME):
        QMessageBox.information(None, "Tamil Popup", "Tamil Popup is already running in the system tray.")
        return 0

    controller = TrayApp(app)  # noqa: F841 - must stay alive for the app's lifetime
    logging.getLogger(APP_NAME).info("Started")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

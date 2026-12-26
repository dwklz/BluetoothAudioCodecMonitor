"""Entry point for Bluetooth Audio Codec Monitor."""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import traceback

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QApplication

from core import __version__
from core.i18n import LANGUAGES, config_dir, init_language, tr
from ui.main_window import MainWindow


def _install_excepthook() -> None:
    log_dir = config_dir()
    log_path = os.path.join(log_dir, "error.log")

    def hook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            os.makedirs(log_dir, exist_ok=True)
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Bluetooth Audio Codec Monitor")
    parser.add_argument(
        "--demo", nargs="?", const="ldac", default=None,
        help="UI preview with sample data: ldac|sbc|aac|waiting|starting|"
             "non_a2dp|no_device|error",
    )
    parser.add_argument(
        "--lang", choices=LANGUAGES, default=None,
        help="UI language override for this run (zh or en); the in-app toggle persists",
    )
    parser.add_argument("--screenshot", default=None, help="Render the window, save a PNG and exit")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    init_language(args.lang)

    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BTAC.Monitor.App.1")
    except Exception:
        pass

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv[:1])
    app.setApplicationName("BluetoothAudioCodecMonitor")
    app.setApplicationDisplayName(tr("app.title"))
    app.setOrganizationName("BTAC")
    app.setApplicationVersion(__version__)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyle("Fusion")
    _install_excepthook()

    window = MainWindow(demo=args.demo)
    window.show()

    if args.screenshot:
        def capture() -> None:
            target = os.path.abspath(args.screenshot)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            pixmap = window.grab()
            ok = pixmap.save(target, "PNG")
            print(f"screenshot: {target} ok={ok} size={pixmap.width()}x{pixmap.height()}")
            window.close()
            app.quit()

        QTimer.singleShot(1000, capture)

    return app.exec()


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    raise SystemExit(main())

from __future__ import annotations

import os
import sys

from .config_store import load_config, save_config


def _configure_qt_dpi() -> None:
    # Avoid Windows warning: SetProcessDpiAwarenessContext failed: access denied.
    if sys.platform.startswith("win"):
        try:
            import ctypes

            user32 = ctypes.windll.user32
            per_monitor_v2 = ctypes.c_void_p(-4)
            user32.SetProcessDpiAwarenessContext(per_monitor_v2)
        except Exception:
            pass
        os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
        os.environ.setdefault("QT_QPA_PLATFORM", "windows:dpiawareness=0")
        os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.window.warning=false")


def run_app() -> None:
    _configure_qt_dpi()
    import sys as _sys

    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import qInstallMessageHandler

    from .ui import MainWindow

    if _sys.platform.startswith("win"):
        def _qt_message_handler(msg_type, context, message):
            text = str(message)
            if (
                "SetProcessDpiAwarenessContext() failed" in text
                or "Qt's default DPI awareness context" in text
            ):
                return
            _sys.stderr.write(f"{text}\n")

        qInstallMessageHandler(_qt_message_handler)

    config = load_config().ensure_valid()
    save_config(config)

    app_args = ["FaceBookAuto"]
    if sys.platform.startswith("win"):
        app_args.extend(["-platform", "windows:dpiawareness=0"])
    app = QApplication(app_args)
    window = MainWindow(config=config)
    window.show()
    app.exec()

"""Rain AI - entry point."""
import sys

from engine.logger import get_logger, install_excepthook, setup_logging


def main():
    setup_logging()
    install_excepthook()
    log = get_logger("main")
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QMessageBox
    app = QApplication(sys.argv)
    app.setApplicationName("Rain AI")
    app.setOrganizationName("RainAI")
    try:
        from ui.context import AppContext
        from ui.main_window import MainWindow
        ctx = AppContext()
        win = MainWindow(ctx, app)
    except Exception as exc:  # startup must never die silently
        log.exception("startup failed")
        QMessageBox.critical(None, "Rain AI failed to start", f"{type(exc).__name__}: {exc}\n\nDetails are in %LOCALAPPDATA%\\RainAI\\Logs.")
        return 1
    win.show()
    log.info("Rain AI started")
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

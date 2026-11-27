"""Logging to %LOCALAPPDATA%\\RainAI\\Logs with timestamp, severity and tracebacks."""
import logging
import sys
from logging.handlers import RotatingFileHandler

_ready = False


def setup_logging():
    global _ready
    if _ready:
        return
    from config.settings import logs_dir
    root = logging.getLogger("rainai")
    root.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    try:
        d = logs_dir()
        d.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(d / "rainai.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        pass
    sh = logging.StreamHandler(sys.stderr)
    sh.setLevel(logging.WARNING)
    sh.setFormatter(fmt)
    root.addHandler(sh)
    _ready = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger("rainai." + name)


def install_excepthook():
    log = get_logger("uncaught")

    def hook(exc_type, exc, tb):
        log.critical("Uncaught exception", exc_info=(exc_type, exc, tb))

    sys.excepthook = hook

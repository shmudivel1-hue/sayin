"""Журнал программы: %APPDATA%\\Skazal\\skazal.log (до 1 МБ, 2 старые копии) + необработанные ошибки потоков."""
from __future__ import annotations

import logging
import logging.handlers
import sys
import threading

from . import VERSION, paths

FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def setup_logging(level: int = logging.INFO, to_stderr: bool = False) -> str:
    path = paths.log_path()
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter(FORMAT))
    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)
    if to_stderr and sys.stderr:
        root.addHandler(logging.StreamHandler(sys.stderr))
    log = logging.getLogger("diktovka.app")

    def log_unhandled(exc_type, exc, tb):
        log.critical("UNHANDLED", exc_info=(exc_type, exc, tb))

    def log_thread_unhandled(args):
        log.critical("UNHANDLED_THREAD=%s", args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    sys.excepthook = log_unhandled
    threading.excepthook = log_thread_unhandled
    log.info("START VERSION=%s EXE=%s LOG=%s", VERSION, sys.executable, path)
    return str(path)

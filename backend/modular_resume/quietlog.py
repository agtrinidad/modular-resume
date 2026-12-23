"""A small log file for runs without a console. Standard library only.

It never holds text from a resume: exceptions are logged by type and place, without their message,
because messages can quote the data that caused them. Only the app and its server may write to it.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
import traceback
from pathlib import Path
from types import TracebackType

SIZE_LIMIT = 512 * 1024
LOG = logging.getLogger("modular_resume")


class BoundedFile(logging.Handler):
    """Opens the file for each record, so two processes can share it, and drops the older half when full."""

    def __init__(self, path: Path, limit: int = SIZE_LIMIT) -> None:
        super().__init__()
        self.path = path
        self.limit = limit

    def emit(self, record: logging.LogRecord) -> None:
        try:
            if self.path.is_file() and self.path.stat().st_size > self.limit:
                kept = self.path.read_bytes()[-self.limit // 2 :]
                self.path.write_bytes(kept[kept.find(b"\n") + 1 :])
            with self.path.open("a", encoding="utf-8") as file:
                file.write(self.format(record) + "\n")
        except OSError:
            pass  # A full or locked disk must not stop the app.


class WithoutMessages(logging.Formatter):
    def formatException(self, ei: object) -> str:
        assert isinstance(ei, tuple)  # noqa: S101
        lines: list[str] = []
        error: BaseException | None = ei[1]
        while error:
            places = "".join(traceback.format_list(traceback.extract_tb(error.__traceback__)))
            lines.append(f"{places}{type(error).__name__} (message left out)")
            error = error.__cause__ or error.__context__
        return "\n".join(lines)


def log_path(data_dir: Path) -> Path:
    return data_dir / "app.log"


def start_log(data_dir: Path) -> Path:
    path = log_path(data_dir)
    handler = BoundedFile(path)
    handler.setFormatter(WithoutMessages("%(asctime)s %(process)d %(levelname)s %(message)s"))
    for name in ("modular_resume", "uvicorn"):
        logger = logging.getLogger(name)
        logger.addHandler(handler)
        logger.propagate = False
    LOG.setLevel(logging.INFO)

    def on_error(
        kind: type[BaseException], error: BaseException, trace: TracebackType | None
    ) -> None:
        LOG.critical("Stopped by an error", exc_info=(kind, error, trace))

    def on_thread_error(args: threading.ExceptHookArgs) -> None:
        if args.exc_value:
            on_error(args.exc_type, args.exc_value, args.exc_traceback)

    sys.excepthook = on_error
    threading.excepthook = on_thread_error
    return path


def give_missing_streams() -> None:
    """pythonw has no stdout or stderr, and libraries expect to be able to write to both."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))

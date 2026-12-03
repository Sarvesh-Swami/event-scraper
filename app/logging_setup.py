"""Logging for the whole app.

Every log line carries the site it belongs to ([devpost], [unstop], ...) and goes to:
  * the console (where uvicorn runs)
  * logs/scrapper.log  (rotating, 5 MB x 5 files)
  * the current search job, so the UI can show it live and save it with the run
"""
from __future__ import annotations

import contextvars
import logging
import logging.handlers
import sys
from pathlib import Path

from app import config

current_site: contextvars.ContextVar = contextvars.ContextVar("current_site", default="app")
current_job: contextvars.ContextVar = contextvars.ContextVar("current_job", default=None)

log = logging.getLogger("scrapper")

FILE_FMT = "%(asctime)s %(levelname)-7s [%(site)s] %(message)s"


class _ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.site = current_site.get()
        return True


class _SafeConsoleHandler(logging.StreamHandler):
    """Windows consoles can't print every character (₹, emoji); never crash on that."""

    def emit(self, record):
        try:
            msg = self.format(record)
            enc = getattr(self.stream, "encoding", None) or "utf-8"
            self.stream.write(msg.encode(enc, "replace").decode(enc, "replace") + "\n")
            self.flush()
        except Exception:
            self.handleError(record)


class _JobHandler(logging.Handler):
    def emit(self, record):
        job = current_job.get()
        if job is None:
            return
        try:
            job.add_log(record.levelname, record.site, record.getMessage(), record.created)
        except Exception:
            pass


def setup_logging() -> None:
    if getattr(log, "_configured", False):
        return
    log.setLevel(getattr(logging, config.LOG_LEVEL.upper(), logging.INFO))
    log.propagate = False
    ctx = _ContextFilter()
    fmt = logging.Formatter(FILE_FMT, "%Y-%m-%d %H:%M:%S")

    Path(config.LOG_DIR).mkdir(parents=True, exist_ok=True)
    fh = logging.handlers.RotatingFileHandler(
        Path(config.LOG_DIR) / "scrapper.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    ch = _SafeConsoleHandler(sys.stderr)
    jh = _JobHandler()
    for h in (fh, ch):
        h.setFormatter(fmt)
    for h in (fh, ch, jh):
        h.addFilter(ctx)
        log.addHandler(h)
    log._configured = True  # type: ignore[attr-defined]

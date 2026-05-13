from __future__ import annotations

import logging
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

_IST = ZoneInfo("Asia/Kolkata")


class _ISTFormatter(logging.Formatter):
    """Formats ``asctime`` using India Standard Time (Asia/Kolkata)."""

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        ct = datetime.fromtimestamp(record.created, tz=_IST)
        if datefmt:
            return ct.strftime(datefmt)
        return ct.strftime("%Y-%m-%d %H:%M:%S") + ",%03d" % int(record.msecs)


def setup_logging(level: str = "INFO", fmt: str | None = None) -> None:
    """Configure root logger once for structured console output (timestamps in IST)."""
    root = logging.getLogger()
    if root.handlers:
        return
    log_level = getattr(logging, level.upper(), logging.INFO)
    root.setLevel(log_level)
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)
    handler.setFormatter(
        _ISTFormatter(fmt or "%(asctime)s | %(levelname)s | %(name)s | %(message)s"),
    )
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)

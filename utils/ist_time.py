"""Wall-clock and storage timestamps in India Standard Time (Asia/Kolkata, UTC+05:30)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final
from zoneinfo import ZoneInfo

IST: Final = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    """Current time as timezone-aware IST."""
    return datetime.now(IST)


def ensure_ist(dt: datetime) -> datetime:
    """Normalize any aware or naive datetime to IST (naive treated as IST wall clock)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt.astimezone(IST)


def ist_iso(dt: datetime | None = None) -> str:
    """ISO-8601 string with +05:30 offset for SQLite and exports."""
    d = ensure_ist(dt or now_ist())
    return d.isoformat()


def ist_minus(**kwargs: float | int) -> datetime:
    """``now_ist() - timedelta(**kwargs)``."""
    return now_ist() - timedelta(**kwargs)

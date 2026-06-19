"""Time helpers (Beijing-time formatting)."""
from __future__ import annotations

from datetime import datetime, timezone, timedelta


def to_beijing_time_str() -> str:
    tz = timezone(timedelta(hours=8))
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")

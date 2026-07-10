"""Small shared helpers used across the store, API, coaching, and CLI layers."""

from __future__ import annotations

from datetime import date as Date
from datetime import datetime, timedelta, timezone

from dateutil import parser as dtparser


def utc_now_iso() -> str:
    """Current UTC time as an ISO-8601 string (the store's timestamp format)."""
    return datetime.now(timezone.utc).isoformat()


def parse_day(value: str | None, default: Date | None = None) -> Date:
    """Parse 'today' | 'now' | 'yesterday' | ISO date into a local Date.

    Empty/None falls back to ``default`` (today unless given).
    """
    if not value or not value.strip():
        return default or Date.today()
    v = value.strip().lower()
    if v in ("today", "now"):
        return Date.today()
    if v == "yesterday":
        return Date.today() - timedelta(days=1)
    return dtparser.isoparse(value).date()


def category_slices(category_minutes: dict[str, float], total: float) -> list[dict]:
    """Category minutes -> [{name, minutes, pct}] sorted by minutes descending."""
    denom = total or 1.0
    return [
        {"name": n, "minutes": round(m, 1), "pct": round(100 * m / denom, 1)}
        for n, m in sorted(category_minutes.items(), key=lambda kv: -kv[1])
    ]

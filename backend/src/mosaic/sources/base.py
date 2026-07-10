"""Shared context and helpers for per-day data sources.

A *source* is an adapter that turns one raw signal (window activity, screen OCR,
Claude Code transcripts, self-logged metrics, browser tabs) into a slice of the
day's facts. Every source's ``collect`` takes the same ``SourceContext`` so the
aggregator can compose them uniformly; adding a new data point means writing one
new module here, not editing the core aggregator.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date as Date
from datetime import datetime

from ..aw.client import AW
from ..config import Settings


@dataclass
class SourceContext:
    """Everything a source might need to produce one day of facts."""

    aw: AW
    settings: Settings
    day: Date
    start: datetime  # local midnight
    end: datetime    # next local midnight
    host: str


def union_minutes(intervals: list[tuple[datetime, datetime]]) -> float:
    """Total minutes covered by a set of possibly-overlapping (start, end) intervals."""
    if not intervals:
        return 0.0
    ordered = sorted(intervals, key=lambda iv: iv[0])
    total = 0.0
    cur_start, cur_end = ordered[0]
    for s, e in ordered[1:]:
        if s <= cur_end:
            cur_end = max(cur_end, e)
        else:
            total += (cur_end - cur_start).total_seconds() / 60.0
            cur_start, cur_end = s, e
    total += (cur_end - cur_start).total_seconds() / 60.0
    return round(total, 1)

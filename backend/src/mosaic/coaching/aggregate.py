"""Compose per-day data sources into a compact DayContext.

This is the cost story: the LLM sees an aggregate (~tens of rows), never raw events.
The actual gathering lives in ``mosaic.sources.*``; this module only orchestrates
them and stitches the results together.
"""

from __future__ import annotations

from datetime import date as Date
from datetime import datetime, time, timedelta

from dateutil import parser as dtparser

from ..aw.client import AW
from ..config import Settings
from ..schemas import DayContext
from ..sources import READ_SOURCES, SourceContext, claude_code, source_enabled


def _day_bounds(day: Date) -> tuple[datetime, datetime]:
    """Local midnight .. next local midnight, as timezone-aware datetimes."""
    start = datetime.combine(day, time.min).astimezone()
    return start, start + timedelta(days=1)


def build_day_context(
    aw: AW,
    settings: Settings,
    day: Date,
    *,
    include_claude_sessions: bool = False,
) -> DayContext:
    start, end = _day_bounds(day)
    sctx = SourceContext(
        aw=aw, settings=settings, day=day, start=start, end=end, host=settings.hostname
    )

    # Each read source respects its config.sources toggle: a disabled source
    # contributes its empty default (absent from the day) rather than erroring.
    collected = {
        src.name: src.collect(sctx) if source_enabled(settings, src.name) else src.default()
        for src in READ_SOURCES
    }
    win = collected["window"]
    domains = collected["web"]
    day_metrics = collected["metrics"]
    screen_excerpts = collected["screen"]

    claude_sessions = []
    claude_code_minutes = 0.0
    if include_claude_sessions and source_enabled(settings, "claude_code"):
        claude_sessions, claude_code_minutes = claude_code.collect(sctx)

    as_of = None
    if day == Date.today() and win.timeline:
        as_of = max(dtparser.isoparse(b.end) for b in win.timeline).isoformat()

    return DayContext(
        date=day,
        horizon="day",
        timezone=str(start.tzinfo),
        total_active_minutes=win.total_active_minutes,
        apps=win.apps,
        timeline=win.timeline,
        sessions=win.sessions,
        category_minutes=win.category_minutes,
        domains=domains,
        metrics=day_metrics,
        screen_excerpts=screen_excerpts,
        claude_sessions=claude_sessions,
        claude_code_minutes=claude_code_minutes,
        as_of=as_of,
    )

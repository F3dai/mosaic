"""Turn a day of raw ActivityWatch events into a compact DayContext.

This is the cost story: the LLM sees an aggregate (~tens of rows), never raw events.
Raw events never leave this function.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date as Date
from datetime import datetime, time, timedelta
from urllib.parse import urlparse

from dateutil import parser as dtparser

from ..aw import buckets as bk
from ..aw import queries as q
from ..aw.client import AW
from ..config import Settings
from .schemas import AppStat, DayContext, DomainStat, MetricReading, TimelineBlock


def _day_bounds(day: Date) -> tuple[datetime, datetime]:
    """Local midnight .. next local midnight, as timezone-aware datetimes."""
    start = datetime.combine(day, time.min).astimezone()
    return start, start + timedelta(days=1)


def _row(ev: dict) -> tuple[float, dict]:
    return float(ev.get("duration", 0.0)), ev.get("data", {}) or {}


def build_day_context(
    aw: AW,
    settings: Settings,
    day: Date,
    *,
    min_block_seconds: int = 60,
    max_blocks: int = 80,
    max_apps: int = 40,
    max_domains: int = 30,
    title_samples_per_app: int = 5,
) -> DayContext:
    host = settings.hostname
    win_b = bk.window_bucket(aw, host)
    afk_b = bk.afk_bucket(aw, host)
    web_b = bk.web_bucket(aw, host)
    start, end = _day_bounds(day)

    apps: list[AppStat] = []
    timeline: list[TimelineBlock] = []
    domains: list[DomainStat] = []
    total_active = 0.0

    if win_b and afk_b:
        app_rows = aw.query(q.breakdown_by_app(win_b, afk_b), start, end)
        tl_rows = aw.query(q.timeline(win_b, afk_b), start, end)

        samples: dict[str, list[str]] = defaultdict(list)
        for ev in tl_rows:
            _, data = _row(ev)
            app, title = data.get("app", "?"), data.get("title", "")
            if title and title not in samples[app] and len(samples[app]) < title_samples_per_app:
                samples[app].append(title)

        for ev in app_rows[:max_apps]:
            dur, data = _row(ev)
            app = data.get("app", "?")
            apps.append(AppStat(app=app, minutes=round(dur / 60, 1), title_samples=samples.get(app, [])))

        for ev in tl_rows:
            dur, data = _row(ev)
            if dur < min_block_seconds:
                continue
            start_dt = dtparser.isoparse(ev["timestamp"]).astimezone()
            end_dt = start_dt + timedelta(seconds=dur)
            timeline.append(
                TimelineBlock(
                    start=start_dt.isoformat(),
                    end=end_dt.isoformat(),
                    app=data.get("app", "?"),
                    title=data.get("title", ""),
                    minutes=round(dur / 60, 1),
                )
            )
            if len(timeline) >= max_blocks:
                break

        total_active = round(sum(_row(e)[0] for e in app_rows) / 60, 1)

    if web_b and afk_b:
        web_rows = aw.query(q.web_active(web_b, afk_b), start, end)
        by_domain: dict[str, float] = defaultdict(float)
        for ev in web_rows:
            dur, data = _row(ev)
            domain = urlparse(data.get("url", "")).netloc or "unknown"
            by_domain[domain] += dur
        domains = [
            DomainStat(domain=d, minutes=round(s / 60, 1))
            for d, s in sorted(by_domain.items(), key=lambda kv: -kv[1])[:max_domains]
        ]

    metrics = _read_metrics(aw, start, end)

    return DayContext(
        date=day,
        horizon="day",
        timezone=str(start.tzinfo),
        total_active_minutes=total_active,
        apps=apps,
        timeline=timeline,
        domains=domains,
        metrics=metrics,
    )


def _read_metrics(aw: AW, start: datetime, end: datetime) -> list[MetricReading]:
    out: list[MetricReading] = []
    for bucket_id in aw.buckets():
        if not bucket_id.startswith("mosaic-metric-"):
            continue
        for ev in aw.get_events(bucket_id, start=start, end=end, limit=-1):
            data = ev.data
            out.append(
                MetricReading(
                    metric=data.get("metric", "?"),
                    kind=data.get("kind", "?"),
                    value=data.get("value"),
                    at=ev.timestamp.isoformat(),
                    note=data.get("note"),
                )
            )
    return out

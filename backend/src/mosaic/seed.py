"""Synthetic-data seeder.

Injects realistic days of window / AFK / web events into a target ActivityWatch
instance (default: the testing store on 5666) so the multi-view dashboard
(calendar, stats, heatmap) has populated data to render — no waiting for real capture.
"""

from __future__ import annotations

from datetime import date as Date
from datetime import datetime, time, timedelta

from aw_core.models import Event

from .aw.client import AW
from .config import Settings, get_settings

# (start_min_from_0900, duration_min, app, title)
_BLOCKS = [
    (0, 35, "Code", "mosaic/pipeline.py — coaching layer"),
    (35, 20, "Code", "mosaic/aggregate.py — DayContext"),
    (55, 15, "com.mitchellh.ghostty", "uv run pytest -q"),
    (70, 20, "Google-chrome", "ActivityWatch docs — Query API"),
    (90, 25, "Code", "mosaic/schemas.py — output models"),
    (115, 5, "Slack", "#engineering"),
    # 12:00–13:00 lunch (AFK)
    (180, 45, "Code", "mosaic/api/app.py — FastAPI routes"),
    (225, 30, "Google-chrome", "Recharts examples — donut chart"),
    (255, 20, "Code", "frontend Timeline.tsx — vis-timeline"),
    (275, 15, "com.mitchellh.ghostty", "git status / commit"),
    (290, 25, "Slack", "#design review"),
    (315, 30, "Code", "mosaic/redaction.py — denylist"),
    (345, 20, "obsidian", "Weekly planning notes"),
    (365, 25, "zoom", "Standup with the team"),
]

_WEB = [
    (70, 20, "https://docs.activitywatch.net/en/latest/examples/working-with-data.html"),
    (225, 30, "https://recharts.org/en-US/examples"),
]


def _at(day: Date, minutes_from_0900: float) -> datetime:
    base = datetime.combine(day, time(9, 0)).astimezone()
    return base + timedelta(minutes=minutes_from_0900)


def seed_one(aw: AW, settings: Settings, day: Date, *, variant: int = 0) -> dict:
    host = settings.hostname
    win_b = f"aw-watcher-window_{host}"
    afk_b = f"aw-watcher-afk_{host}"
    web_b = "aw-watcher-web-chrome"
    aw.create_bucket(win_b, "currentwindow")
    aw.create_bucket(afk_b, "afkstatus")
    aw.create_bucket(web_b, "web.tab.current")

    # Vary which blocks appear so days differ (drop a few based on variant).
    drop = variant % 5
    blocks = _BLOCKS[: len(_BLOCKS) - drop] if drop else _BLOCKS

    n_win = 0
    last_end = 0.0
    for start, dur, app, title in blocks:
        aw.insert_event(
            win_b,
            Event(timestamp=_at(day, start), duration=timedelta(minutes=dur),
                  data={"app": app, "title": title}),
        )
        last_end = max(last_end, start + dur)
        n_win += 1

    # AFK: active 09:00-12:00, lunch 12:00-13:00, active 13:00-end
    for start, dur, status in [(0, 180, "not-afk"), (180, 60, "afk"),
                               (240, max(1, last_end - 240), "not-afk")]:
        aw.insert_event(
            afk_b,
            Event(timestamp=_at(day, start), duration=timedelta(minutes=dur), data={"status": status}),
        )

    n_web = 0
    for start, dur, url_ in _WEB:
        aw.insert_event(
            web_b,
            Event(timestamp=_at(day, start), duration=timedelta(minutes=dur),
                  data={"url": url_, "title": url_, "audible": False}),
        )
        n_web += 1
    return {"window": n_win, "web": n_web}


def seed(settings: Settings | None = None, *, day: Date | None = None,
         days: int = 1, url: str | None = None) -> dict:
    settings = settings or get_settings()
    end_day = day or Date.today()
    aw = AW(url or settings.aw_testing_url, name="mosaic-seed")

    total = {"days": 0, "window": 0, "web": 0}
    for i in range(days):
        d = end_day - timedelta(days=i)
        if d.weekday() == 6:  # skip Sundays for realism
            continue
        info = seed_one(aw, settings, d, variant=i)
        total["days"] += 1
        total["window"] += info["window"]
        total["web"] += info["web"]
    total["url"] = aw.url
    total["through"] = str(end_day)
    return total

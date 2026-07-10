"""Window/AFK activity source — the spine of the timeline.

Produces the app breakdown, the chronological timeline blocks, category minutes
(computed over ALL active events, before any display cap), merged focus sessions,
and total active minutes.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from dateutil import parser as dtparser

from ..aw import buckets as bk
from ..aw import queries as q
from ..taxonomy import categorize
from ..schemas import AppStat, TimelineBlock, WorkSession
from .base import SourceContext

# kwin/plasma events with no title are lock-screen / overview noise, not activity.
_GHOST_APPS = ("kwin_wayland", "org.kde.plasmashell")


@dataclass
class WindowFacts:
    apps: list[AppStat] = field(default_factory=list)
    timeline: list[TimelineBlock] = field(default_factory=list)
    sessions: list[WorkSession] = field(default_factory=list)
    category_minutes: dict[str, float] = field(default_factory=dict)
    total_active_minutes: float = 0.0


def collect(
    sctx: SourceContext,
    *,
    min_block_seconds: int = 60,
    max_apps: int = 40,
    title_samples_per_app: int = 5,
) -> WindowFacts:
    win_b = bk.window_bucket(sctx.aw, sctx.host)
    afk_b = bk.afk_bucket(sctx.aw, sctx.host)
    if not (win_b and afk_b):
        return WindowFacts()

    app_rows = sctx.aw.query(q.breakdown_by_app(win_b, afk_b), sctx.start, sctx.end)
    tl_rows = sctx.aw.query(q.timeline(win_b, afk_b), sctx.start, sctx.end)

    # Title samples per app (for project reconstruction + browser sub-categorization)
    samples: dict[str, list[str]] = defaultdict(list)
    for ev in tl_rows:
        data = ev.get("data", {}) or {}
        app, title = data.get("app", "?"), data.get("title", "")
        if title and title not in samples[app] and len(samples[app]) < title_samples_per_app:
            samples[app].append(title)

    apps = [
        AppStat(
            app=(data := ev.get("data", {}) or {}).get("app", "?"),
            minutes=round(float(ev.get("duration", 0.0)) / 60, 1),
            title_samples=samples.get(data.get("app", "?"), []),
        )
        for ev in app_rows[:max_apps]
    ]

    timeline: list[TimelineBlock] = []
    category_minutes: dict[str, float] = defaultdict(float)
    for ev in tl_rows:
        dur = float(ev.get("duration", 0.0))
        data = ev.get("data", {}) or {}
        app = data.get("app", "?")
        title = data.get("title", "")
        if not title and app in _GHOST_APPS:
            continue
        if dur > 0:
            category_minutes[categorize(app, title)] += dur / 60
        if dur < min_block_seconds:
            continue
        # Keep every qualifying block: the timeline is the source of truth for the
        # calendar and feed, and spans the whole day. Compaction for the LLM prompt
        # happens at the prompt boundary (downsampled, not chronologically truncated).
        start_dt = dtparser.isoparse(ev["timestamp"]).astimezone()
        end_dt = start_dt + timedelta(seconds=dur)
        timeline.append(TimelineBlock(
            start=start_dt.isoformat(), end=end_dt.isoformat(),
            app=app, title=title, minutes=round(dur / 60, 1),
        ))

    total_active = round(sum(float(e.get("duration", 0.0)) for e in app_rows) / 60, 1)

    return WindowFacts(
        apps=apps,
        timeline=timeline,
        sessions=merge_sessions(timeline),
        category_minutes={k: round(v, 1) for k, v in category_minutes.items()},
        total_active_minutes=total_active,
    )


def merge_sessions(
    timeline: list[TimelineBlock],
    gap_minutes: float = 10.0,
    min_session_minutes: float = 3.0,
) -> list[WorkSession]:
    """Merge consecutive timeline blocks into focus sessions, bridging gaps up to gap_minutes."""
    if not timeline:
        return []
    items = sorted(timeline, key=lambda b: b.start)
    sessions: list[WorkSession] = []
    cur_start = items[0].start
    cur_end = items[0].end
    cur_apps: list[str] = [items[0].app]
    cur_titles: list[str] = [items[0].title] if items[0].title else []
    cur_minutes = items[0].minutes
    cur_cat = categorize(items[0].app, items[0].title)

    def flush() -> None:
        if cur_minutes >= min_session_minutes:
            sessions.append(WorkSession(
                start=cur_start, end=cur_end, category=cur_cat,
                minutes=round(cur_minutes, 1), apps=cur_apps[:4], titles=cur_titles[:6],
            ))

    for block in items[1:]:
        gap = (dtparser.isoparse(block.start) - dtparser.isoparse(cur_end)).total_seconds() / 60.0
        if gap <= gap_minutes:
            if dtparser.isoparse(block.end) > dtparser.isoparse(cur_end):
                cur_end = block.end
            cur_minutes += block.minutes
            if block.app not in cur_apps:
                cur_apps.append(block.app)
            if block.title and block.title not in cur_titles:
                cur_titles.append(block.title)
        else:
            flush()
            cur_start, cur_end = block.start, block.end
            cur_apps = [block.app]
            cur_titles = [block.title] if block.title else []
            cur_minutes = block.minutes
            cur_cat = categorize(block.app, block.title)

    flush()
    return sessions

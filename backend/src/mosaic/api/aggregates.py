"""View aggregations for the multi-view dashboard.

Calendar / Stats / Tasks / heatmap derive purely from captured activity (no LLM).
Feed adds the stored coaching narrative + projects when a run exists for the day.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date as Date
from datetime import datetime, time, timedelta

from dateutil import parser as dtparser

from ..aw import buckets as bk
from ..aw.client import AW
from ..aw.queries import _afk_filtered
from ..coaching.aggregate import build_day_context
from ..coaching.llm import _categorize
from ..config import Settings
from ..store import repo


def _aw(settings: Settings) -> AW:
    return AW(settings.aw_url, name="mosaic-api")


def _categories(ctx) -> list[dict]:
    agg: dict[str, float] = defaultdict(float)
    for a in ctx.apps:
        agg[_categorize(a.app)] += a.minutes
    total = sum(agg.values()) or 1.0
    return [
        {"name": n, "minutes": round(m, 1), "hours": round(m / 60, 2), "pct": round(100 * m / total, 1)}
        for n, m in sorted(agg.items(), key=lambda kv: -kv[1])
    ]


def _tasks(ctx, output=None) -> list[dict]:
    if output is not None and output.projects.projects:
        tasks = []
        for p in output.projects.projects:
            cat = _categorize(p.apps[0]) if p.apps else "Other"
            for t in p.tasks:
                tasks.append({"title": t.task, "project": p.project, "category": cat,
                              "minutes": round(t.minutes, 1)})
        if tasks:
            return sorted(tasks, key=lambda x: -x["minutes"])
    # fallback: group timeline blocks by title
    agg: dict[str, list] = defaultdict(lambda: [0.0, ""])
    for b in ctx.timeline:
        key = b.title or b.app
        agg[key][0] += b.minutes
        agg[key][1] = b.app
    out = [{"title": k, "project": _categorize(app), "category": _categorize(app), "minutes": round(m, 1)}
           for k, (m, app) in agg.items()]
    return sorted(out, key=lambda x: -x["minutes"])


def feed_data(settings: Settings, day: Date) -> dict:
    aw = _aw(settings)
    ctx = build_day_context(aw, settings, day)
    output = repo.get_output(settings, day)
    cats = _categories(ctx)
    total = ctx.total_active_minutes or sum(a.minutes for a in ctx.apps)

    def cat_min(name: str) -> float:
        return next((c["minutes"] for c in cats if c["name"] == name), 0.0)

    stats = [
        {"label": "Total", "hours": round(total / 60, 1)},
        {"label": "Focus work", "hours": round(cat_min("Coding") / 60, 1)},
        {"label": "Messaging", "hours": round(cat_min("Comms") / 60, 1)},
        {"label": "Browsing", "hours": round(cat_min("Browsing") / 60, 1)},
    ]
    return {
        "date": str(day),
        "total_minutes": round(total, 1),
        "categories": cats,
        "stats": stats,
        "tasks": _tasks(ctx, output),
        "narrative": output.narrative.model_dump(mode="json") if output else None,
    }


def _day_bars(aw: AW, settings: Settings, days: int) -> list[dict]:
    today = Date.today()
    rows = []
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        ctx = build_day_context(aw, settings, d)
        cats = _categories(ctx)
        rows.append({
            "date": str(d), "weekday": d.strftime("%a"),
            "total_minutes": round(ctx.total_active_minutes, 1),
            "segments": [{"category": c["name"], "minutes": c["minutes"]} for c in cats],
        })
    return rows


def stats_data(settings: Settings, days: int = 7) -> dict:
    aw = _aw(settings)
    bars = _day_bars(aw, settings, days)
    totals: dict[str, float] = defaultdict(float)
    for r in bars:
        for s in r["segments"]:
            totals[s["category"]] += s["minutes"]
    workdays = [r for r in bars if r["total_minutes"] > 0]
    avg = round(sum(r["total_minutes"] for r in workdays) / max(1, len(workdays)) / 60, 1)
    total_period = sum(totals.values()) or 1.0
    cat_totals = [
        {"name": n, "minutes": round(m, 1), "hours": round(m / 60, 1), "pct": round(100 * m / total_period, 1)}
        for n, m in sorted(totals.items(), key=lambda kv: -kv[1])
    ]
    return {"days": bars, "avg_per_workday_hours": avg,
            "total_hours": round(sum(totals.values()) / 60, 1), "category_totals": cat_totals}


def heatmap_data(settings: Settings, days: int = 182) -> dict:
    aw = _aw(settings)
    host = settings.hostname
    win, afk = bk.window_bucket(aw, host), bk.afk_bucket(aw, host)
    today = Date.today()
    start_date = today - timedelta(days=days - 1)
    out = []
    by_day: dict[str, float] = defaultdict(float)
    if win and afk:
        start = datetime.combine(start_date, time.min).astimezone()
        end = datetime.combine(today, time.min).astimezone() + timedelta(days=1)
        q = _afk_filtered("window", win, afk) + ["RETURN = sort_by_timestamp(window);"]
        for e in aw.query(q, start, end):
            ts = dtparser.isoparse(e["timestamp"]).astimezone()
            by_day[str(ts.date())] += float(e.get("duration", 0)) / 60
    for i in range(days):
        d = start_date + timedelta(days=i)
        out.append({"date": str(d), "minutes": round(by_day.get(str(d), 0.0), 1)})
    return {"days": out, "start": str(start_date), "end": str(today)}


def tasks_data(settings: Settings, days: int = 7) -> dict:
    aw = _aw(settings)
    bars = _day_bars(aw, settings, days)
    today = Date.today()
    all_tasks = []
    for i in range(days):
        d = today - timedelta(days=i)
        ctx = build_day_context(aw, settings, d)
        output = repo.get_output(settings, d)
        for t in _tasks(ctx, output):
            all_tasks.append({**t, "date": str(d)})
    all_tasks.sort(key=lambda x: (x["date"], x["minutes"]), reverse=True)
    return {"bars": bars, "tasks": all_tasks}


def _to_dt(v) -> datetime:
    return v if isinstance(v, datetime) else dtparser.isoparse(v)


def _coalesce_blocks(blocks: list[dict], gap_min: float = 6.0) -> list[dict]:
    """Merge consecutive same-category blocks (bridging gaps up to ``gap_min``)
    into session blocks, so the calendar shows readable sessions rather than every
    window-focus flicker. The merged block keeps the title of its longest member.
    """
    items = sorted(blocks, key=lambda b: _to_dt(b["start"]))
    out: list[dict] = []
    for b in items:
        s, e = _to_dt(b["start"]), _to_dt(b["end"])
        if out:
            cur = out[-1]
            cur_end = _to_dt(cur["end"])
            same = b["category"] == cur["category"]
            close = (s - cur_end).total_seconds() / 60.0 <= gap_min
            if same and close:
                if e > cur_end:
                    cur["end"] = b["end"]
                cur["minutes"] = round(cur["minutes"] + b["minutes"], 1)
                if b["minutes"] > cur["_lead"]:
                    cur["title"], cur["app"], cur["_lead"] = b["title"], b["app"], b["minutes"]
                continue
        out.append({**b, "_lead": b["minutes"]})
    for c in out:
        c.pop("_lead", None)
    return out


def calendar_data(settings: Settings, day: Date) -> dict:
    aw = _aw(settings)
    monday = day - timedelta(days=day.weekday())
    week = []
    for i in range(7):
        d = monday + timedelta(days=i)
        ctx = build_day_context(aw, settings, d)
        blocks = [
            {"start": b.start, "end": b.end, "title": b.title or b.app, "app": b.app,
             "category": _categorize(b.app), "minutes": b.minutes}
            for b in ctx.timeline
        ]
        blocks = _coalesce_blocks(blocks, gap_min=15.0)
        week.append({"date": str(d), "weekday": d.strftime("%a"), "day": d.day, "blocks": blocks})
    return {"week_start": str(monday), "days": week}


def goals_data(settings: Settings, target_hours: float = 35.0) -> dict:
    aw = _aw(settings)
    today = Date.today()
    monday = today - timedelta(days=today.weekday())
    total = 0.0
    today_total = 0.0
    for i in range((today - monday).days + 1):
        d = monday + timedelta(days=i)
        ctx = build_day_context(aw, settings, d)
        total += ctx.total_active_minutes
        if d == today:
            today_total = ctx.total_active_minutes
    return {
        "total_hours": round(total / 60, 1),
        "today_hours": round(today_total / 60, 1),
        "target_hours": target_hours,
        "pct": round(min(100, 100 * (total / 60) / target_hours), 1) if target_hours else 0,
    }

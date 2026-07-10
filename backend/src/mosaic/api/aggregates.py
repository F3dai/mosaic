"""View aggregations for the multi-view dashboard.

Calendar / Stats / Tasks / heatmap derive purely from captured activity (no LLM).
Feed adds the stored coaching narrative + projects when a run exists for the day.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date as Date
from datetime import datetime, timedelta

from dateutil import parser as dtparser

from ..aw.client import AW
from ..coaching.aggregate import build_day_context
from ..taxonomy import categorize as _categorize
from ..config import Settings
from ..store import repo, rollups


def _aw(settings: Settings) -> AW:
    return AW(settings.aw_url, name="mosaic-api")


def _categories(ctx) -> list[dict]:
    # Use precomputed category_minutes (from all timeline blocks) if available,
    # otherwise fall back to app-level categorization.
    if ctx.category_minutes:
        agg = dict(ctx.category_minutes)
    else:
        agg = defaultdict(float)
        for a in ctx.apps:
            agg[_categorize(a.app)] += a.minutes
    total = sum(agg.values()) or 1.0
    return [
        {"name": n, "minutes": round(m, 1), "hours": round(m / 60, 2), "pct": round(100 * m / total, 1)}
        for n, m in sorted(agg.items(), key=lambda kv: -kv[1])
    ]


def _is_background_filler(task) -> bool:
    """Background-agent placeholder rows: no foreground evidence, or self-described as such.

    Agent minutes overlap foreground minutes, so these rows double-count the day and
    crowd out real tasks. Agent throughput is already shown in the Claude Code stat.
    """
    if not task.evidence_titles and not task.evidence_apps:
        return True
    text = task.task.lower()
    return "background agent" in text or "no distinct foreground" in text


def _tasks(ctx, output=None) -> list[dict]:
    if output is not None and output.projects.projects:
        tasks = []
        for p in output.projects.projects:
            cat = _categorize(p.apps[0]) if p.apps else "Other"
            for t in p.tasks:
                if _is_background_filler(t):
                    continue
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


def _deltas(cats: list[dict], total: float, day: Date, settings: Settings) -> dict | None:
    """Compare today's categories/total against yesterday's stored coaching narrative."""
    prior = repo.get_output(settings, day - timedelta(days=1))
    if prior is None:
        return None
    prior_by_cat = {c.name: c.pct for c in prior.narrative.categories}
    cat_deltas = [
        {"name": c["name"], "pct_delta": round(c["pct"] - prior_by_cat.get(c["name"], 0.0), 1)}
        for c in cats
    ]
    return {
        "total_minutes_delta": round(total - prior.narrative.total_active_minutes, 1),
        "focus_score_delta": None,  # filled in only when today also has a stored run (see below)
        "categories": cat_deltas,
    }


def feed_data(settings: Settings, day: Date) -> dict:
    with _aw(settings) as aw:
        ctx = build_day_context(aw, settings, day, include_claude_sessions=True)
    # Populate the rollup so stats/trends see fresh numbers for this day without recomputing.
    rollups.upsert(settings, day, ctx, finalized=(day < Date.today()))
    output = repo.get_output(settings, day)
    cats = _categories(ctx)
    total = ctx.total_active_minutes or sum(a.minutes for a in ctx.apps)

    def cat_min(name: str) -> float:
        return next((c["minutes"] for c in cats if c["name"] == name), 0.0)

    # Focus work = foreground Coding + AI window time only. Agent throughput is its
    # own stat — blending them (the old "Deep work" max()) contradicted the focus
    # score whenever agents ran long while the foreground fragmented.
    focus_work = cat_min("Coding") + cat_min("AI")

    stats = [
        {"label": "Total", "hours": round(total / 60, 1)},
        {"label": "Focus work", "hours": round(focus_work / 60, 1)},
        {"label": "Messaging", "hours": round(cat_min("Comms") / 60, 1)},
        {"label": "Browsing", "hours": round(cat_min("Browsing") / 60, 1)},
    ]
    if ctx.claude_sessions:
        stats.append({
            "label": f"Agents ({len(ctx.claude_sessions)} Claude sessions)",
            "hours": round(ctx.claude_code_minutes / 60, 1),
        })
    deltas = _deltas(cats, total, day, settings)
    if deltas is not None and output is not None:
        prior = repo.get_output(settings, day - timedelta(days=1))
        if prior is not None:
            deltas["focus_score_delta"] = output.narrative.focus_score - prior.narrative.focus_score

    # Narrative freshness: when was the stored narrative generated, and how much
    # activity has accrued since (only meaningful for a still-in-progress today).
    run_row = repo.get_run(settings, day)
    narrative_generated_at = run_row["created_at"] if run_row else None
    activity_since = None
    if narrative_generated_at and day == Date.today():
        gen_dt = dtparser.isoparse(narrative_generated_at)
        activity_since = round(
            sum(b.minutes for b in ctx.timeline if dtparser.isoparse(b.start) > gen_dt), 1
        )

    return {
        "date": str(day),
        "as_of": ctx.as_of,
        "total_minutes": round(total, 1),
        "categories": cats,
        "stats": stats,
        "tasks": _tasks(ctx, output),
        "narrative": output.narrative.model_dump(mode="json") if output else None,
        "narrative_generated_at": narrative_generated_at,
        "activity_since_narrative": activity_since,
        "deltas": deltas,
        "plan": repo.get_plan(settings, day),
        "commitments": repo.list_commitments(settings, limit=5),
    }


def _bars_from_rollups(settings: Settings, start_date: Date, days: int) -> list[dict]:
    """Day bars (total + category segments) read straight from stored rollups."""
    today = Date.today()
    rollups.ensure_range(settings, start_date, today)
    by_date = {r["date"]: r for r in rollups.get_range(settings, start_date, today)}
    out = []
    for i in range(days):
        d = start_date + timedelta(days=i)
        r = by_date.get(str(d))
        cats = r["category_minutes"] if r else {}
        segments = [{"category": n, "minutes": round(m, 1)}
                    for n, m in sorted(cats.items(), key=lambda kv: -kv[1])]
        out.append({
            "date": str(d), "weekday": d.strftime("%a"),
            "total_minutes": round(r["total_minutes"], 1) if r else 0.0,
            "segments": segments,
        })
    return out


def stats_data(settings: Settings, days: int = 7) -> dict:
    start_date = Date.today() - timedelta(days=days - 1)
    bars = _bars_from_rollups(settings, start_date, days)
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


def trends_data(settings: Settings, days: int = 30) -> dict:
    """Longitudinal series over the rollup store: totals, start times, deep work,
    fragmentation, and category mix — pure SQL, no re-aggregation."""
    today = Date.today()
    start_date = today - timedelta(days=days - 1)
    rollups.ensure_range(settings, start_date, today)
    by_date = {r["date"]: r for r in rollups.get_range(settings, start_date, today)}

    series = []
    for i in range(days):
        d = start_date + timedelta(days=i)
        r = by_date.get(str(d))
        first_min = None
        if r and r["first_activity"]:
            fdt = dtparser.isoparse(r["first_activity"]).astimezone()
            first_min = fdt.hour * 60 + fdt.minute
        series.append({
            "date": str(d),
            "weekday": d.strftime("%a"),
            "total_minutes": round(r["total_minutes"], 1) if r else 0.0,
            "first_activity_min": first_min,
            "session_count": r["session_count"] if r else 0,
            "longest_session_minutes": round(r["longest_session_minutes"], 1) if r else 0.0,
            "claude_code_minutes": round(r["claude_code_minutes"], 1) if r else 0.0,
            "category_minutes": r["category_minutes"] if r else {},
        })

    active = [s for s in series if s["total_minutes"] > 0]
    starts = [s["first_activity_min"] for s in series if s["first_activity_min"] is not None]
    avg_start = round(sum(starts) / len(starts)) if starts else None

    # Deep-work streak: consecutive most-recent days with Claude Code or Coding time.
    streak = 0
    for s in reversed(series):
        if s["claude_code_minutes"] > 0 or s["category_minutes"].get("Coding", 0) > 0:
            streak += 1
        else:
            break

    cat_totals: dict[str, float] = defaultdict(float)
    for s in series:
        for n, m in s["category_minutes"].items():
            cat_totals[n] += m
    categories = [{"name": n, "minutes": round(m, 1)}
                  for n, m in sorted(cat_totals.items(), key=lambda kv: -kv[1])]

    return {
        "days": series,
        "summary": {
            "avg_start_min": avg_start,
            "avg_total_minutes": round(sum(s["total_minutes"] for s in active) / max(1, len(active)), 1),
            "active_days": len(active),
            "deep_work_streak": streak,
            "categories": categories,
        },
    }


def heatmap_data(settings: Settings, days: int = 182) -> dict:
    today = Date.today()
    start_date = today - timedelta(days=days - 1)
    rollups.ensure_range(settings, start_date, today)
    by_date = {r["date"]: r["total_minutes"] for r in rollups.get_range(settings, start_date, today)}
    out = [
        {"date": str(start_date + timedelta(days=i)),
         "minutes": round(by_date.get(str(start_date + timedelta(days=i)), 0.0), 1)}
        for i in range(days)
    ]
    return {"days": out, "start": str(start_date), "end": str(today)}


def tasks_data(settings: Settings, days: int = 7) -> dict:
    today = Date.today()
    start_date = today - timedelta(days=days - 1)
    bars = _bars_from_rollups(settings, start_date, days)
    all_tasks = []
    with _aw(settings) as aw:
        for i in range(days):
            d = today - timedelta(days=i)
            output = repo.get_output(settings, d)
            if output is not None and output.projects.projects:
                ctx = None  # tasks come from the stored run; no need to re-aggregate
            else:
                ctx = build_day_context(aw, settings, d)  # only days without a run pay this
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
    monday = day - timedelta(days=day.weekday())
    week = []
    with _aw(settings) as aw:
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
    today = Date.today()
    monday = today - timedelta(days=today.weekday())
    total = 0.0
    today_total = 0.0
    with _aw(settings) as aw:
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

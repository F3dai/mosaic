"""Per-day rollups: compute a numeric day summary once, store it, read it back as SQL.

Closed days are immutable — computed once, marked ``finalized``, and never
recomputed unless the taxonomy version changes (which invalidates their category
labels). Today is always recomputed live. Stats / goals / heatmap / trends read
these rows instead of re-aggregating raw ActivityWatch events on every request.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date as Date
from datetime import datetime, timedelta, timezone

from dateutil import parser as dtparser

from ..aw.client import AW
from ..config import Settings
from ..schemas import DayContext
from ..taxonomy import TAXONOMY_VERSION
from ..util import utc_now_iso as _now
from .db import open_db


def summarize(ctx: DayContext) -> dict:
    """Derive the numeric day summary from a DayContext (pure, no I/O)."""
    from ..coaching.scoring import compute_focus

    session_mins = [s.minutes for s in ctx.sessions]
    starts = [b.start for b in ctx.timeline]
    ends = [b.end for b in ctx.timeline]
    return {
        "focus_score": compute_focus(ctx).score,
        "total_minutes": round(ctx.total_active_minutes, 1),
        "category_minutes": ctx.category_minutes,
        "session_count": len(ctx.sessions),
        "longest_session_minutes": round(max(session_mins), 1) if session_mins else 0.0,
        "first_activity": min(starts) if starts else None,
        "last_activity": max(ends) if ends else None,
        "claude_code_minutes": round(ctx.claude_code_minutes, 1),
        "claude_session_count": len(ctx.claude_sessions),
    }


def summarize_rollups(rows: list[dict]) -> dict:
    """Trend summary over rollup rows (or row-shaped dicts), ordered ascending by date:
    average start time, average total over active days, deep-work streak counted from
    the most recent row backwards, and category totals sorted by minutes."""
    starts: list[int] = []
    for r in rows:
        if r.get("first_activity"):
            fdt = dtparser.isoparse(r["first_activity"]).astimezone()
            starts.append(fdt.hour * 60 + fdt.minute)
    active = [r["total_minutes"] for r in rows if r["total_minutes"] > 0]

    # Deep-work streak: consecutive most-recent days with Claude Code or Coding time.
    streak = 0
    for r in reversed(rows):
        if r["claude_code_minutes"] > 0 or r["category_minutes"].get("Coding", 0) > 0:
            streak += 1
        else:
            break

    cats: dict[str, float] = defaultdict(float)
    for r in rows:
        for n, m in r["category_minutes"].items():
            cats[n] += m

    return {
        "avg_start_min": round(sum(starts) / len(starts)) if starts else None,
        "avg_total_minutes": round(sum(active) / max(1, len(active)), 1),
        "active_days": len(active),
        "deep_work_streak": streak,
        "categories": [{"name": n, "minutes": round(m, 1)}
                       for n, m in sorted(cats.items(), key=lambda kv: -kv[1])],
    }


def upsert(settings: Settings, day: Date, ctx: DayContext, *, finalized: bool) -> None:
    s = summarize(ctx)
    with open_db(settings.db_path) as conn:
        conn.execute(
            """INSERT INTO day_summaries
               (date, total_minutes, category_minutes, session_count, longest_session_minutes,
                first_activity, last_activity, claude_code_minutes, claude_session_count,
                focus_score, taxonomy_version, finalized, computed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(date) DO UPDATE SET
                 total_minutes=excluded.total_minutes,
                 category_minutes=excluded.category_minutes,
                 session_count=excluded.session_count,
                 longest_session_minutes=excluded.longest_session_minutes,
                 first_activity=excluded.first_activity,
                 last_activity=excluded.last_activity,
                 claude_code_minutes=excluded.claude_code_minutes,
                 claude_session_count=excluded.claude_session_count,
                 focus_score=excluded.focus_score,
                 taxonomy_version=excluded.taxonomy_version,
                 finalized=excluded.finalized,
                 computed_at=excluded.computed_at""",
            (
                str(day), s["total_minutes"], json.dumps(s["category_minutes"]),
                s["session_count"], s["longest_session_minutes"], s["first_activity"],
                s["last_activity"], s["claude_code_minutes"], s["claude_session_count"],
                s["focus_score"], TAXONOMY_VERSION, 1 if finalized else 0, _now(),
            ),
        )
        conn.commit()


def _row_to_dict(row) -> dict:
    d = dict(row)
    d["category_minutes"] = json.loads(d.get("category_minutes") or "{}")
    d["finalized"] = bool(d["finalized"])
    return d


def get(settings: Settings, day: Date | str) -> dict | None:
    with open_db(settings.db_path) as conn:
        row = conn.execute("SELECT * FROM day_summaries WHERE date=?", (str(day),)).fetchone()
        return _row_to_dict(row) if row else None


def get_range(settings: Settings, start: Date, end: Date) -> list[dict]:
    """All summaries in [start, end] inclusive, ascending by date."""
    with open_db(settings.db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM day_summaries WHERE date >= ? AND date <= ? ORDER BY date",
            (str(start), str(end)),
        ).fetchall()
        return [_row_to_dict(r) for r in rows]


# Today's row is never final but is treated as fresh for a short window so repeated
# dashboard loads within a minute or two don't each re-aggregate.
_TODAY_TTL_SECONDS = 120


def _is_fresh(existing: dict | None, day: Date) -> bool:
    if existing is None or existing["taxonomy_version"] != TAXONOMY_VERSION:
        return False
    if day < Date.today():
        return existing["finalized"]
    # today: fresh only if very recently computed
    computed_at = existing.get("computed_at")
    if not computed_at:
        return False
    age = (datetime.now(timezone.utc) - dtparser.isoparse(computed_at)).total_seconds()
    return age < _TODAY_TTL_SECONDS


def ensure_range(settings: Settings, start: Date, end: Date, *, aw: AW | None = None) -> None:
    """Compute + store any missing/stale day summaries in [start, end].

    Closed days are finalized (computed once, forever). Today is refreshed. Reuses a
    single AW connection and the batched Claude scan, so a 30-day backfill is cheap.
    """
    from ..coaching.aggregate import build_day_context

    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    todo = [d for d in days if not _is_fresh(get(settings, d), d)]
    if not todo:
        return

    owns_aw = aw is None
    aw = aw or AW(settings.aw_url, name="mosaic-rollup")
    try:
        for d in todo:
            ctx = build_day_context(aw, settings, d, include_claude_sessions=True)
            upsert(settings, d, ctx, finalized=(d < Date.today()))
    finally:
        if owns_aw:
            aw.close()

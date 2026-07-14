"""Assemble a ReflectContext for one day from the ingested metric rows.

Everything here is deterministic SQL + arithmetic — no LLM. The context powers
the dashboard charts directly and doubles as the digest the pipeline hands to
the LLM for interpretation.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date as Date
from datetime import timedelta

from dateutil import parser as dtparser

from ..coaching.redaction import load_denylist
from ..config import Settings
from ..sources.base import union_minutes
from ..store.db import open_db
from ..util import utc_now_iso as _now
from .schemas import (
    BaselineDelta,
    ProjectActivity,
    PromptSample,
    ReflectContext,
    SecretDetection,
    TrendPoint,
)

_TOP_TOOLS = 12
_TOP_BASH = 12
_TOP_FILES = 10
_TOP_PROJECTS = 10
_TREND_DAYS = 30


def _load_counter(raw: str | None) -> Counter:
    try:
        return Counter({str(k): int(v) for k, v in json.loads(raw or "{}").items()})
    except Exception:  # noqa: BLE001
        return Counter()


def _rows_for(conn, start: Date, end: Date) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM reflect_sessions WHERE day BETWEEN ? AND ?",
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    return [dict(r) for r in rows]


def _day_minutes(rows: list[dict]) -> float:
    spans = []
    for r in rows:
        try:
            spans.append((dtparser.isoparse(r["started_at"]), dtparser.isoparse(r["ended_at"])))
        except Exception:  # noqa: BLE001
            continue
    return union_minutes(spans)


def build_context(day: Date, settings: Settings, *, max_prompt_samples: int = 25) -> ReflectContext:
    trend_start = day - timedelta(days=_TREND_DAYS - 1)
    with open_db(settings.db_path) as conn:
        window_rows = _rows_for(conn, trend_start, day)
        sample_rows = conn.execute(
            "SELECT ts, project, text FROM reflect_prompts WHERE day=? ORDER BY ts",
            (day.isoformat(),),
        ).fetchall()

    rows = [r for r in window_rows if r["day"] == day.isoformat()]
    base_rows = [r for r in window_rows
                 if (day - timedelta(days=7)).isoformat() <= r["day"] < day.isoformat()]

    ctx = ReflectContext(date=day, generated_at=_now())
    if not rows and not sample_rows:
        return ctx

    ctx.sessions = len(rows)
    ctx.minutes = _day_minutes(rows)

    models, tools, bash, files, slash, hours = (Counter() for _ in range(6))
    secret_kinds: list[SecretDetection] = []
    per_project: dict[str, ProjectActivity] = {}
    short_prompts = 0

    for r in rows:
        ctx.prompts += r["prompts"]
        ctx.assistant_msgs += r["assistant_msgs"]
        ctx.tool_calls += r["tool_calls"]
        ctx.interrupts += r["interrupts"]
        ctx.tool_errors += r["tool_errors"]
        ctx.compactions += r["compactions"]
        ctx.continuations += r["continuations"]
        ctx.duplicate_prompts += r["duplicate_prompts"]
        ctx.input_tokens += r["input_tokens"]
        ctx.output_tokens += r["output_tokens"]
        ctx.cache_read_tokens += r["cache_read_tokens"]
        ctx.cache_write_tokens += r["cache_write_tokens"]
        short_prompts += r["short_prompts"]
        models.update(_load_counter(r["model_json"]))
        tools.update(_load_counter(r["tool_json"]))
        bash.update(_load_counter(r["bash_json"]))
        files.update(_load_counter(r["files_json"]))
        slash.update(_load_counter(r["slash_json"]))
        hours.update(_load_counter(r["hour_json"]))
        for kind in json.loads(r["secret_kinds_json"] or "[]"):
            secret_kinds.append(SecretDetection(day=r["day"], project=r["project"] or "?", kind=kind))

        proj = per_project.setdefault(r["project"] or "?", ProjectActivity(project=r["project"] or "?"))
        proj.sessions += 1
        proj.prompts += r["prompts"]
        try:
            proj.minutes += (
                dtparser.isoparse(r["ended_at"]) - dtparser.isoparse(r["started_at"])
            ).total_seconds() / 60.0
        except Exception:  # noqa: BLE001
            pass

    ctx.model_mix = dict(models.most_common())
    ctx.tool_histogram = dict(tools.most_common(_TOP_TOOLS))
    ctx.bash_command_types = dict(bash.most_common(_TOP_BASH))
    ctx.top_edited_files = [(f, n) for f, n in files.most_common(_TOP_FILES)]
    ctx.slash_command_counts = dict(slash.most_common())
    ctx.hour_histogram = {int(h): n for h, n in sorted(hours.items(), key=lambda kv: int(kv[0]))}
    ctx.per_project = sorted(per_project.values(), key=lambda p: -p.minutes)[:_TOP_PROJECTS]
    for p in ctx.per_project:
        p.minutes = round(p.minutes, 1)

    if ctx.prompts:
        ctx.autonomy_ratio = round(ctx.assistant_msgs / ctx.prompts, 1)
        ctx.short_prompt_pct = round(100 * short_prompts / ctx.prompts, 1)
    reads, edits = tools.get("Read", 0), sum(tools.get(t, 0) for t in ("Edit", "Write", "MultiEdit", "NotebookEdit"))
    if edits:
        ctx.read_edit_ratio = round(reads / edits, 2)
    if ctx.tool_calls:
        ctx.tool_error_rate = round(100 * ctx.tool_errors / ctx.tool_calls, 1)
    ctx.secret_detections = secret_kinds

    ctx.baselines = _baselines(ctx, base_rows)
    ctx.trend_days = _TREND_DAYS
    ctx.trend, ctx.most_active_weekday, ctx.peak_hour = _build_trend(window_rows, trend_start, day)
    ctx.prompt_samples, ctx.omitted_samples = _samples(
        [dict(r) for r in sample_rows], settings, max_prompt_samples
    )
    return ctx


def _build_trend(
    window_rows: list[dict], start: Date, end: Date
) -> tuple[list[TrendPoint], str | None, int | None]:
    """Daily totals across the trend window, plus the most active weekday and
    peak prompt hour computed over the same window (not just today)."""
    by_day: dict[str, list[dict]] = {}
    for r in window_rows:
        by_day.setdefault(r["day"], []).append(r)

    trend: list[TrendPoint] = []
    weekday_minutes: Counter = Counter()
    hour_totals: Counter = Counter()
    d = start
    while d <= end:
        key = d.isoformat()
        day_rows = by_day.get(key, [])
        minutes = _day_minutes(day_rows)
        prompts = sum(r["prompts"] for r in day_rows)
        trend.append(TrendPoint(date=key, sessions=len(day_rows), minutes=round(minutes, 1), prompts=prompts))
        if minutes:
            weekday_minutes[d.strftime("%A")] += minutes
        for r in day_rows:
            for h, n in _load_counter(r["hour_json"]).items():
                hour_totals[int(h)] += n
        d += timedelta(days=1)

    most_active = weekday_minutes.most_common(1)[0][0] if weekday_minutes else None
    peak_hour = hour_totals.most_common(1)[0][0] if hour_totals else None
    return trend, most_active, peak_hour


def _baselines(ctx: ReflectContext, base_rows: list[dict]) -> list[BaselineDelta]:
    """Per-day averages over the trailing week, for 'today vs your normal'."""
    by_day: dict[str, list[dict]] = {}
    for r in base_rows:
        by_day.setdefault(r["day"], []).append(r)
    days = len(by_day)

    def avg(metric_fn) -> float | None:
        if not days:
            return None
        return round(sum(metric_fn(rs) for rs in by_day.values()) / days, 1)

    def summed(col: str):
        return lambda rs: sum(r[col] for r in rs)

    specs = [
        ("sessions", float(ctx.sessions), lambda rs: len(rs)),
        ("minutes", ctx.minutes, _day_minutes),
        ("prompts", float(ctx.prompts), summed("prompts")),
        ("interrupts", float(ctx.interrupts), summed("interrupts")),
        ("autonomy_ratio", ctx.autonomy_ratio,
         lambda rs: (sum(r["assistant_msgs"] for r in rs) / max(1, sum(r["prompts"] for r in rs)))),
        ("tool_error_rate", ctx.tool_error_rate,
         lambda rs: (100 * sum(r["tool_errors"] for r in rs) / max(1, sum(r["tool_calls"] for r in rs)))),
    ]
    return [BaselineDelta(metric=m, today=t, avg_7d=avg(fn)) for m, t, fn in specs]


def _samples(
    rows: list[dict], settings: Settings, max_samples: int
) -> tuple[list[PromptSample], int]:
    """Evenly-spaced sample of the day's stored excerpts, denylist applied.

    Secret values were already stripped at ingest; here the user's redaction
    denylist (title patterns) drops whole excerpts — masking a fragment of a
    free-text prompt is less safe than omitting it.
    """
    denylist = load_denylist(settings.redaction_path)
    patterns = [re.compile(p) for p in denylist.title_regex] if denylist.enabled else []
    kept, omitted = [], 0
    for r in rows:
        if any(p.search(r["text"]) for p in patterns):
            omitted += 1
            continue
        kept.append(PromptSample(ts=r["ts"] or "", project=r["project"] or "?", text=r["text"]))
    if len(kept) > max_samples:
        step = len(kept) / max_samples
        kept = [kept[int(i * step)] for i in range(max_samples)]
    return kept, omitted

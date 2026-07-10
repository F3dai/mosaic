"""Orchestrate one coaching run end to end."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date as Date
from datetime import timedelta

from dateutil import parser as dtparser

from ..aw.client import AW
from ..config import Settings, get_settings
from ..store import markdown, repo, rollups
from .aggregate import build_day_context
from .llm import LLMClient
from .prompts import build, build_week
from .redaction import RedactionAudit, load_denylist, scrub
from .schemas import CategorySlice, CoachingOutput, DayContext
from .scoring import compute_focus


def _trend_before(settings: Settings, day: Date, lookback: int = 7) -> dict | None:
    """Summarize the ``lookback`` days *before* ``day`` from the rollup store, in the
    same shape trends_data.summary uses, for the coach's week-level context block."""
    start = day - timedelta(days=lookback)
    rows = rollups.get_range(settings, start, day - timedelta(days=1))
    if not rows:
        return None

    starts, totals, cats = [], [], defaultdict(float)
    streak_active = 0
    for r in rows:
        totals.append(r["total_minutes"])
        if r["first_activity"]:
            fdt = dtparser.isoparse(r["first_activity"]).astimezone()
            starts.append(fdt.hour * 60 + fdt.minute)
        for n, m in r["category_minutes"].items():
            cats[n] += m
    for r in reversed(rows):
        if r["claude_code_minutes"] > 0 or r["category_minutes"].get("Coding", 0) > 0:
            streak_active += 1
        else:
            break

    active = [t for t in totals if t > 0]
    return {
        "summary": {
            "avg_start_min": round(sum(starts) / len(starts)) if starts else None,
            "avg_total_minutes": round(sum(active) / max(1, len(active)), 1),
            "active_days": len(active),
            "deep_work_streak": streak_active,
            "categories": [{"name": n, "minutes": round(m, 1)}
                           for n, m in sorted(cats.items(), key=lambda kv: -kv[1])],
        }
    }


@dataclass
class RunResult:
    context: DayContext
    audit: RedactionAudit
    output: CoachingOutput | None
    provider: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    run_id: int | None = None
    export_path: str | None = None


def run(
    day: Date,
    settings: Settings | None = None,
    *,
    provider: str | None = None,
    horizon: str = "day",
    aw_url: str | None = None,
    dry_run: bool = False,
    persist: bool = True,
) -> RunResult:
    settings = settings or get_settings()
    settings.ensure_dirs()

    with AW(aw_url or settings.aw_url, name="mosaic-coach") as aw:
        context = build_day_context(aw, settings, day, include_claude_sessions=True)

    denylist = load_denylist(settings.redaction_path)
    scrubbed, audit = scrub(context, denylist, send_title_samples=settings.send_title_samples)

    if dry_run:
        return RunResult(context=scrubbed, audit=audit, output=None)

    prior = repo.get_output(settings, day - timedelta(days=1), horizon) if horizon == "day" else None
    trend = _trend_before(settings, day) if horizon == "day" else None
    plan = repo.get_plan(settings, day)
    commitment = repo.get_latest_pending_commitment(settings, day)
    backlog = repo.list_automation_backlog(settings) if horizon == "day" else None
    focus = compute_focus(scrubbed)

    profile = settings.active_profile(provider)
    system, user = build(
        horizon, scrubbed, prior=prior, trend=trend,
        plan=plan, commitment=commitment, backlog=backlog, focus=focus,
    )
    client = LLMClient(profile)

    t0 = time.time()
    output = client.complete(system=system, user=user, schema=CoachingOutput)
    latency_ms = int((time.time() - t0) * 1000)

    # Normalize the dates/horizon regardless of what the model echoed, and enforce
    # the deterministic focus score — the model interprets, code measures.
    output.narrative.date = day
    output.narrative.horizon = horizon
    output.projects.date = day
    output.automation.date = day
    output.narrative.focus_score = focus.score

    run_id = None
    export_path = None
    if persist:
        run_id = repo.save_run(
            settings,
            output=output,
            ctx_json=scrubbed.model_dump_json(),
            audit_json=audit.model_dump_json(),
            provider=profile.name,
            model=profile.model,
        )
        repo.log_llm_call(
            settings,
            run_id=run_id,
            provider=profile.name,
            model=profile.model,
            prompt=user,
            response=output.model_dump_json(),
            input_tokens=None,
            output_tokens=None,
            latency_ms=latency_ms,
        )
        if horizon == "day":
            repo.upsert_automation_candidates(settings, day, output.automation.candidates)
            rollups.upsert(settings, day, context, finalized=(day < Date.today()))
            # Accountability loop: record today's ONE recommendation as a pending
            # commitment, and settle the previous one with the model's verdict.
            if output.narrative.recommendation.strip():
                repo.save_commitment(settings, day, output.narrative.recommendation.strip())
            check = output.narrative.commitment_check
            if commitment is not None and check is not None:
                repo.evaluate_commitment(
                    settings, commitment["date"],
                    verdict=check.verdict, note=check.note, evaluated_on=day,
                )
        export_path = str(markdown.export(settings, output))

    return RunResult(
        context=scrubbed,
        audit=audit,
        output=output,
        provider=profile.name,
        model=profile.model,
        latency_ms=latency_ms,
        run_id=run_id,
        export_path=export_path,
    )


def run_week(
    end_day: Date,
    settings: Settings | None = None,
    *,
    provider: str | None = None,
    persist: bool = True,
) -> RunResult:
    """Weekly review over the 7 days ending at ``end_day`` — one structural change for next week.

    Reads only stored/derived data (rollups, day narratives, plans, commitments) — no raw
    events and no re-redaction; day-level scrubbing already happened before anything was stored.
    """
    import json

    settings = settings or get_settings()
    settings.ensure_dirs()

    start = end_day - timedelta(days=6)
    with AW(settings.aw_url, name="mosaic-coach") as aw:
        rollups.ensure_range(settings, start, end_day, aw=aw)
    rows = rollups.get_range(settings, start, end_day)
    if not rows:
        raise RuntimeError(f"No activity rollups for {start}..{end_day}; nothing to review.")

    day_narratives, plans = [], []
    for r in rows:
        out = repo.get_output(settings, r["date"])
        if out is not None:
            day_narratives.append({"date": r["date"], "headline": out.narrative.headline})
        p = repo.get_plan(settings, r["date"])
        if p:
            plans.append(p)
    commitments = [c for c in repo.list_commitments(settings, limit=14)
                   if str(start) <= c["date"] <= str(end_day)]

    totals = [r["total_minutes"] for r in rows if r["total_minutes"] > 0]
    scores = [r["focus_score"] for r in rows if r.get("focus_score") is not None and r["total_minutes"] > 0]
    avg_focus = int(round(sum(scores) / len(scores))) if scores else 0
    total_minutes = sum(totals)
    categories: dict[str, float] = defaultdict(float)
    for r in rows:
        for n, m in r["category_minutes"].items():
            categories[n] += m

    profile = settings.active_profile(provider)
    system, user = build_week(
        end_day, rows, day_narratives, plans, commitments,
        avg_focus=avg_focus, total_minutes=total_minutes, categories=dict(categories),
    )
    client = LLMClient(profile)

    t0 = time.time()
    output = client.complete(system=system, user=user, schema=CoachingOutput)
    latency_ms = int((time.time() - t0) * 1000)

    # Normalize; numeric echo fields come from stored data, not the model.
    output.narrative.date = end_day
    output.narrative.horizon = "week"
    output.narrative.focus_score = avg_focus
    output.narrative.total_active_minutes = round(total_minutes, 1)
    total_or_one = total_minutes or 1.0
    output.narrative.categories = [
        CategorySlice(name=n, minutes=round(m, 1), pct=round(100 * m / total_or_one, 1))
        for n, m in sorted(categories.items(), key=lambda kv: -kv[1])
    ]
    output.projects.date = end_day
    output.automation.date = end_day

    run_id = None
    export_path = None
    audit = RedactionAudit()
    week_ctx = DayContext(date=end_day, horizon="week", total_active_minutes=total_minutes,
                          category_minutes=dict(categories))
    if persist:
        run_id = repo.save_run(
            settings,
            output=output,
            ctx_json=json.dumps({"week_prompt": user}),
            audit_json=audit.model_dump_json(),
            provider=profile.name,
            model=profile.model,
        )
        repo.log_llm_call(
            settings, run_id=run_id, provider=profile.name, model=profile.model,
            prompt=user, response=output.model_dump_json(),
            input_tokens=None, output_tokens=None, latency_ms=latency_ms,
        )
        export_path = str(markdown.export(settings, output))

    return RunResult(
        context=week_ctx, audit=audit, output=output,
        provider=profile.name, model=profile.model,
        latency_ms=latency_ms, run_id=run_id, export_path=export_path,
    )

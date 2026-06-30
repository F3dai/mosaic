"""FastAPI app exposing the dashboard contract.

Timeline/breakdown come live from ActivityWatch (via build_day_context); summary /
projects / automation / metrics come from Mosaic's SQLite store. This is a local,
single-user, localhost-only view, so it shows the user their own real titles —
redaction applies to the cloud-LLM path, not to the user's own dashboard.
"""

from __future__ import annotations

from datetime import date as Date
from datetime import datetime, timedelta
from pathlib import Path

from dateutil import parser as dtparser
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..aw.client import AW
from ..coaching.aggregate import build_day_context
from ..coaching.llm import _categorize as categorize
from ..coaching.schemas import DailyNarrative
from ..config import get_settings
from ..ingest import metrics as metric_ingest
from ..store import repo
from . import aggregates


def _day(value: str | None) -> Date:
    if not value or value.lower() in ("today", "now"):
        return Date.today()
    if value.lower() == "yesterday":
        return Date.today() - timedelta(days=1)
    return dtparser.isoparse(value).date()


app = FastAPI(title="Mosaic", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    s = get_settings()
    aw_ok = True
    try:
        AW(s.aw_url, name="mosaic-api").buckets()
    except Exception:  # noqa: BLE001
        aw_ok = False
    return {"aw": "up" if aw_ok else "down", "provider": s.llm_provider, "model": s.active_profile().model}


@app.get("/api/timeline")
def timeline(date: str | None = None) -> dict:
    s = get_settings()
    ctx = build_day_context(AW(s.aw_url, name="mosaic-api"), s, _day(date))
    blocks = [
        {"start": b.start, "end": b.end, "app": b.app, "title": b.title,
         "minutes": b.minutes, "category": categorize(b.app)}
        for b in ctx.timeline
    ]
    return {"date": str(ctx.date), "total_minutes": ctx.total_active_minutes, "blocks": blocks}


@app.get("/api/breakdown")
def breakdown(date: str | None = None, by: str = "category") -> dict:
    s = get_settings()
    ctx = build_day_context(AW(s.aw_url, name="mosaic-api"), s, _day(date))
    total = ctx.total_active_minutes or sum(a.minutes for a in ctx.apps) or 1.0
    if by == "app":
        items = [{"name": a.app, "minutes": a.minutes, "pct": round(100 * a.minutes / total, 1)} for a in ctx.apps]
    else:
        agg: dict[str, float] = {}
        for a in ctx.apps:
            agg[categorize(a.app)] = agg.get(categorize(a.app), 0) + a.minutes
        items = [{"name": n, "minutes": round(m, 1), "pct": round(100 * m / total, 1)}
                 for n, m in sorted(agg.items(), key=lambda kv: -kv[1])]
    return {"date": str(ctx.date), "total_minutes": round(total, 1), "by": by, "items": items}


@app.get("/api/summary")
def summary(date: str | None = None) -> dict:
    s = get_settings()
    out = repo.get_output(s, _day(date))
    if out is None:
        raise HTTPException(404, "No coaching run for this date yet. Run a coach pass first.")
    return {"narrative": out.narrative.model_dump(mode="json"), "projects": out.projects.model_dump(mode="json")}


@app.put("/api/summary")
def update_summary(narrative: DailyNarrative, date: str | None = None) -> dict:
    s = get_settings()
    out = repo.update_narrative(s, _day(date), narrative)
    if out is None:
        raise HTTPException(404, "No coaching run to edit for this date.")
    return out.narrative.model_dump(mode="json")


@app.get("/api/automation")
def automation(date: str | None = None) -> dict:
    s = get_settings()
    out = repo.get_output(s, _day(date))
    if out is None:
        raise HTTPException(404, "No coaching run for this date yet.")
    return out.automation.model_dump(mode="json")


@app.get("/api/metrics")
def metrics(date: str | None = None) -> dict:
    s = get_settings()
    aw = AW(s.aw_url, name="mosaic-api")
    defs = metric_ingest.list_defs(s)
    recent: list[dict] = []
    for d in defs:
        bid = metric_ingest.bucket_id(s, d["id"])
        try:
            for ev in aw.get_events(bid, limit=5):
                recent.append({"metric": ev.data.get("metric"), "value": ev.data.get("value"),
                               "at": ev.timestamp.isoformat(), "note": ev.data.get("note")})
        except Exception:  # noqa: BLE001
            pass
    recent.sort(key=lambda r: r["at"], reverse=True)
    return {"defs": defs, "recent": recent[:20]}


class MetricLog(BaseModel):
    value: str
    note: str | None = None
    at: str | None = None


@app.post("/api/metrics/{metric_id}/log")
def log_metric(metric_id: str, body: MetricLog) -> dict:
    s = get_settings()
    return metric_ingest.log(s, id=metric_id, value=body.value, note=body.note, at=body.at)


class CoachRun(BaseModel):
    date: str | None = None
    provider: str | None = None


@app.get("/api/feed")
def feed(date: str | None = None) -> dict:
    return aggregates.feed_data(get_settings(), _day(date))


@app.get("/api/stats")
def stats(days: int = 7) -> dict:
    return aggregates.stats_data(get_settings(), days)


@app.get("/api/heatmap")
def heatmap(days: int = 182) -> dict:
    return aggregates.heatmap_data(get_settings(), days)


@app.get("/api/tasks")
def tasks(days: int = 7) -> dict:
    return aggregates.tasks_data(get_settings(), days)


@app.get("/api/calendar")
def calendar(date: str | None = None) -> dict:
    return aggregates.calendar_data(get_settings(), _day(date))


@app.get("/api/goals")
def goals() -> dict:
    return aggregates.goals_data(get_settings())


@app.post("/api/coach/run")
def coach_run(body: CoachRun) -> dict:
    from ..coaching import pipeline

    s = get_settings()
    result = pipeline.run(_day(body.date), s, provider=body.provider)
    out = result.output
    return {
        "status": "done",
        "run_id": result.run_id,
        "provider": result.provider,
        "model": result.model,
        "latency_ms": result.latency_ms,
        "headline": out.narrative.headline if out else None,
    }


# ---------------------------------------------------------------------------
# SPA static file serving — mount the built frontend/dist/ directory.
# All non-/api/* requests fall through to index.html so the React router works.
# Only active when frontend/dist exists (i.e. after `npm run build`).
# ---------------------------------------------------------------------------

_DIST = Path(__file__).parents[4] / "frontend" / "dist"

if _DIST.exists():
    _ASSETS = _DIST / "assets"
    if _ASSETS.exists():
        app.mount("/assets", StaticFiles(directory=_ASSETS), name="assets")

    @app.get("/{_full_path:path}", include_in_schema=False)
    def _spa(_full_path: str) -> FileResponse:
        return FileResponse(_DIST / "index.html")

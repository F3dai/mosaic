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

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from ..aw.client import AW
from ..coaching.aggregate import build_day_context
from ..taxonomy import categorize
from ..coaching.schemas import DailyNarrative
from ..config import CONFIG_FILE, get_settings
from ..ingest import metrics as metric_ingest
from ..store import repo
from ..util import category_slices, parse_day as _day
from . import aggregates, settings_io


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
        with AW(s.aw_url, name="mosaic-api") as aw:
            aw.buckets()
    except Exception:  # noqa: BLE001
        aw_ok = False
    return {"aw": "up" if aw_ok else "down", "provider": s.llm_provider, "model": s.active_profile().model}


@app.get("/api/timeline")
def timeline(date: str | None = None) -> dict:
    s = get_settings()
    with AW(s.aw_url, name="mosaic-api") as aw:
        ctx = build_day_context(aw, s, _day(date))
    blocks = [
        {"start": b.start, "end": b.end, "app": b.app, "title": b.title,
         "minutes": b.minutes, "category": categorize(b.app)}
        for b in ctx.timeline
    ]
    return {"date": str(ctx.date), "total_minutes": ctx.total_active_minutes, "blocks": blocks}


@app.get("/api/breakdown")
def breakdown(date: str | None = None, by: str = "category") -> dict:
    s = get_settings()
    with AW(s.aw_url, name="mosaic-api") as aw:
        ctx = build_day_context(aw, s, _day(date))
    total = ctx.total_active_minutes or sum(a.minutes for a in ctx.apps) or 1.0
    if by == "app":
        items = [{"name": a.app, "minutes": a.minutes, "pct": round(100 * a.minutes / total, 1)} for a in ctx.apps]
    else:
        agg: dict[str, float] = {}
        for a in ctx.apps:
            agg[categorize(a.app)] = agg.get(categorize(a.app), 0) + a.minutes
        items = category_slices(agg, total)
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
    payload = out.automation.model_dump(mode="json")
    payload["recurring"] = repo.get_recurring_automation_candidates(s, min_days_seen=2)
    payload["backlog"] = repo.list_automation_backlog(s)
    return payload


class AutomationStatus(BaseModel):
    status: str  # new | accepted | built | dismissed


@app.post("/api/automation/{workflow_key}/status")
def automation_status(workflow_key: str, body: AutomationStatus) -> dict:
    s = get_settings()
    if body.status not in ("new", "accepted", "built", "dismissed"):
        raise HTTPException(422, f"Invalid status '{body.status}'.")
    if not repo.set_automation_status(s, workflow_key, body.status):
        raise HTTPException(404, f"No candidate '{workflow_key}'.")
    return {"workflow_key": workflow_key, "status": body.status}


@app.post("/api/automation/{workflow_key}/build")
def automation_build(workflow_key: str) -> dict:
    """Draft a real script for this workflow via the configured LLM. Takes a minute or two."""
    from ..coaching import automate as automate_mod

    s = get_settings()
    try:
        return automate_mod.build(s, workflow_key)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


class PlanBody(BaseModel):
    priorities: list[str]
    note: str | None = None


@app.get("/api/plan")
def get_plan(date: str | None = None) -> dict:
    s = get_settings()
    plan = repo.get_plan(s, _day(date))
    return plan or {"date": str(_day(date)), "priorities": [], "note": None}


@app.put("/api/plan")
def put_plan(body: PlanBody, date: str | None = None) -> dict:
    s = get_settings()
    priorities = [p.strip() for p in body.priorities if p.strip()]
    return repo.set_plan(s, _day(date), priorities, note=body.note)


@app.get("/api/commitments")
def commitments(limit: int = 14) -> dict:
    s = get_settings()
    return {"commitments": repo.list_commitments(s, limit=limit)}


@app.get("/api/weekly")
def weekly() -> dict:
    """The most recent weekly review, if any."""
    s = get_settings()
    rows = repo.list_runs(s, limit=60)
    week_dates = [r["date"] for r in rows if r["horizon"] == "week"]
    if not week_dates:
        raise HTTPException(404, "No weekly review yet. Run: mosaic coach run --horizon week")
    out = repo.get_output(s, max(week_dates), horizon="week")
    if out is None:
        raise HTTPException(404, "No weekly review yet.")
    return {"narrative": out.narrative.model_dump(mode="json")}


@app.get("/api/metrics")
def metrics(date: str | None = None) -> dict:
    s = get_settings()
    defs = metric_ingest.list_defs(s)
    recent: list[dict] = []
    with AW(s.aw_url, name="mosaic-api") as aw:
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


@app.get("/api/trends")
def trends(days: int = 30) -> dict:
    return aggregates.trends_data(get_settings(), days)


@app.get("/api/tasks")
def tasks(days: int = 7) -> dict:
    return aggregates.tasks_data(get_settings(), days)


@app.get("/api/calendar")
def calendar(date: str | None = None) -> dict:
    return aggregates.calendar_data(get_settings(), _day(date))


@app.get("/api/goals")
def goals() -> dict:
    return aggregates.goals_data(get_settings())


@app.get("/api/screenshots")
def screenshots(date: str | None = None) -> dict:
    """Return screenshot events for a given day, newest first."""
    import httpx

    s = get_settings()
    try:
        day = _day(date)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(422, f"Invalid date '{date}'.") from exc
    bucket = f"mosaic-screen_{s.hostname}"
    start = datetime.combine(day, datetime.min.time()).astimezone()
    end = start + timedelta(days=1)
    try:
        r = httpx.get(
            f"{s.aw_url}/api/0/buckets/{bucket}/events",
            params={"start": start.isoformat(), "end": end.isoformat(), "limit": -1},
            timeout=3,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"ActivityWatch unreachable: {exc}") from exc
    if r.status_code == 404:
        # bucket doesn't exist yet — no captures on this machine, not an error
        return {"date": str(day), "screenshots": []}
    if r.status_code != 200:
        raise HTTPException(502, f"ActivityWatch returned HTTP {r.status_code} for {bucket}.")
    items: list[dict] = []
    for ev in r.json():
        data = ev.get("data", {})
        image_path = data.get("image_path")
        if not image_path or "/" not in image_path:
            continue
        # image_path may store UTC date; resolve to whichever file actually exists
        stored = s.screenshots_dir / image_path
        if not stored.exists():
            # try local-date equivalent (file moved from UTC dir)
            _, filename_part = image_path.split("/", 1)
            local_path = str(day) + "/" + filename_part
            if (s.screenshots_dir / local_path).exists():
                image_path = local_path
            else:
                continue  # file gone, skip
        items.append({
            "timestamp": ev["timestamp"],
            "image_url": f"/api/screenshots/image/{image_path}",
            "text_preview": data.get("text", "")[:200],
            "chars": data.get("chars", 0),
        })
    return {"date": str(day), "screenshots": items}


@app.get("/api/screenshots/image/{date}/{filename}")
def screenshot_image(date: str, filename: str) -> FileResponse:
    """Serve a saved screenshot JPEG."""
    s = get_settings()
    # Path segments must be a plain ISO date + a bare filename — no traversal.
    if any(seg in part for part in (date, filename) for seg in ("..", "/", "\\")):
        raise HTTPException(404, "Screenshot not found")
    try:
        Date.fromisoformat(date)
    except ValueError:
        raise HTTPException(404, "Screenshot not found") from None
    path = s.screenshots_dir / date / filename
    if not path.resolve().is_relative_to(s.screenshots_dir.resolve()):
        raise HTTPException(404, "Screenshot not found")
    if not path.exists() or not path.is_file():
        raise HTTPException(404, "Screenshot not found")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/api/reflect")
def reflect(date: str | None = None) -> dict:
    """A stored daily reflection (latest by default) plus its computed context."""
    import json as _json

    s = get_settings()
    row = repo.get_reflect_run(s, _day(date) if date else None)
    if row is None:
        raise HTTPException(404, "No reflection yet. Run: mosaic reflect run")
    return {
        "output": _json.loads(row["output_json"] or "{}"),
        "context": _json.loads(row["day_context_json"] or "{}"),
        "meta": {"date": row["date"], "provider": row["provider"], "model": row["model"],
                 "created_at": row["created_at"]},
        "history": repo.list_reflect_runs(s, limit=14),
    }


class ReflectRun(BaseModel):
    date: str | None = None
    provider: str | None = None


@app.post("/api/reflect/run")
def reflect_run(body: ReflectRun) -> dict:
    from ..coaching.llm import LLMError
    from ..reflect import pipeline as reflect_pipeline

    s = get_settings()
    try:
        result = reflect_pipeline.run_reflect(_day(body.date), s, provider=body.provider)
    except LLMError as exc:
        raise HTTPException(502, f"LLM provider failed: {exc}") from exc
    out = result.output
    return {
        "status": "done",
        "run_id": result.run_id,
        "provider": result.provider,
        "model": result.model,
        "latency_ms": result.latency_ms,
        "headline": out.headline if out else None,
    }


@app.get("/api/reflect/preview")
def reflect_preview(date: str | None = None) -> dict:
    """Dry-run digest — byte-for-byte what a run would send to the model."""
    from ..reflect import pipeline as reflect_pipeline

    s = get_settings()
    result = reflect_pipeline.run_reflect(_day(date), s, dry_run=True)
    return {
        "context": result.context.model_dump(mode="json"),
        "prompt_text_included": result.context.prompt_text_included,
    }


@app.post("/api/coach/run")
def coach_run(body: CoachRun) -> dict:
    from ..coaching import pipeline
    from ..coaching.llm import LLMError

    s = get_settings()
    try:
        result = pipeline.run(_day(body.date), s, provider=body.provider)
    except LLMError as exc:
        raise HTTPException(502, f"LLM provider failed: {exc}") from exc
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
# Settings + redaction management (localhost-only; drives the Settings UI).
# GET returns the effective config; PUT validates + writes the TOML files, then
# clears the get_settings cache so subsequent reads reflect the change.
# ---------------------------------------------------------------------------


def _reset_settings_cache() -> None:
    """Drop the cached Settings (and its cached .config) so reads re-read TOML."""
    try:
        get_settings().__dict__.pop("config", None)
    except Exception:  # noqa: BLE001
        pass
    get_settings.cache_clear()


def _settings_meta() -> dict:
    s = get_settings()
    return {
        "config_path": str(CONFIG_FILE),
        "exists": CONFIG_FILE.exists(),
        "llm_provider": s.llm_provider,
        "llm_model": s.active_profile().model,
    }


@app.get("/api/settings")
def get_settings_endpoint() -> dict:
    s = get_settings()
    return {"config": s.config.model_dump(mode="json"), "meta": _settings_meta()}


@app.put("/api/settings")
def put_settings(body: dict) -> dict:
    """Merge a partial/full MosaicConfig-shaped payload, validate, and persist it."""
    try:
        new, restart_required = settings_io.write_config(body)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors()) from exc
    _reset_settings_cache()
    return {
        "config": new.model_dump(mode="json"),
        "meta": _settings_meta(),
        "restart_required": restart_required,
    }


@app.get("/api/redaction")
def get_redaction() -> dict:
    s = get_settings()
    denylist, exists = settings_io.read_redaction(s.redaction_path)
    return {
        "redaction": denylist.model_dump(mode="json"),
        "path": str(s.redaction_path),
        # Whether the redaction.toml file is present on disk.
        "exists": exists,
        # Effective state: filtering only happens when the file exists AND the
        # master toggle is on. When inactive, titles/apps/domains go unfiltered.
        "active": exists and denylist.enabled,
    }


@app.put("/api/redaction")
def put_redaction(body: dict) -> dict:
    s = get_settings()
    try:
        denylist = settings_io.write_redaction(body, path=s.redaction_path)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors()) from exc
    return {
        "redaction": denylist.model_dump(mode="json"),
        "path": str(s.redaction_path),
        "exists": True,
        "active": denylist.enabled,
    }


# ---------------------------------------------------------------------------
# LLM provider introspection + connectivity check (drives the Settings UI).
# ---------------------------------------------------------------------------

# Curated display suggestions for OpenRouter; the UI also accepts a custom slug.
_OPENROUTER_MODELS = [
    "anthropic/claude-opus-4-8",
    "anthropic/claude-sonnet-5",
    "google/gemini-3.5-flash",
    "google/gemini-3-flash",
]
_CLAUDE_CODE_MODELS = ["sonnet", "opus", "haiku"]
_OLLAMA_FALLBACK = ["qwen3:8b", "llama3.1:8b"]


def _ollama_models(base_url: str | None) -> list[str]:
    """Best-effort list of locally-installed ollama models; static fallback on any error."""
    import httpx

    # base_url is the OpenAI-compatible endpoint (…/v1); derive the ollama host root.
    root = (base_url or "http://127.0.0.1:11434/v1").rstrip("/")
    if root.endswith("/v1"):
        root = root[: -len("/v1")]
    try:
        r = httpx.get(f"{root}/api/tags", timeout=1.5)
        r.raise_for_status()
        names = [m["name"] for m in r.json().get("models", []) if m.get("name")]
        return names or _OLLAMA_FALLBACK
    except Exception:  # noqa: BLE001 — never hang or fail this endpoint
        return _OLLAMA_FALLBACK


@app.get("/api/llm/models")
def llm_models() -> dict:
    """Selectable model names per provider (curated for cloud, dynamic for ollama)."""
    s = get_settings()
    ollama_base = s.profiles().get("ollama").base_url if "ollama" in s.profiles() else None
    return {
        "providers": {
            "openrouter": _OPENROUTER_MODELS,
            "ollama": _ollama_models(ollama_base),
            "claude_code": _CLAUDE_CODE_MODELS,
            "mock": ["mock"],
        }
    }


class LLMTest(BaseModel):
    provider: str | None = None
    model: str | None = None


@app.post("/api/llm/test")
def llm_test(body: LLMTest) -> dict:
    """Minimal connectivity check against a provider; never raises (ok=false on error)."""
    from ..coaching.llm import LLMClient

    s = get_settings()
    try:
        profile = s.active_profile(body.provider)
    except ValueError as exc:
        return {"ok": False, "provider": body.provider or s.llm_provider,
                "model": body.model or "", "detail": str(exc)[:300]}
    if body.model:
        profile = profile.model_copy(update={"model": body.model})

    try:
        reply = LLMClient(profile).complete_text(
            system="Reply with the single word: ok", user="ping", max_tokens=16
        )
        detail = "Connected."
        snippet = (reply or "").strip()[:60]
        if snippet:
            detail = f"Connected. ({snippet})"
        return {"ok": True, "provider": profile.name, "model": profile.model, "detail": detail}
    except Exception as exc:  # noqa: BLE001 — endpoint must never raise (LLMError included)
        detail = str(exc).strip()[:300]
        low = detail.lower()
        if profile.name == "claude_code" and any(
            k in low for k in ("login", "auth", "unauthor", "not logged", "sign in", "credential")
        ):
            detail += (" — Run `claude login` in a terminal to sign in to your "
                       "Claude subscription.")
        return {"ok": False, "provider": profile.name, "model": profile.model, "detail": detail}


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

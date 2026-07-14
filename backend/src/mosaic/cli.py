"""Mosaic command line — `mosaic <command>`."""

from __future__ import annotations

import os
from datetime import date as Date
from datetime import timedelta
from pathlib import Path

import typer

from .config import get_settings
from .util import parse_day as _parse_day

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Mosaic — personal activity intelligence")
metric_app = typer.Typer(no_args_is_help=True, help="Define and log custom metrics")
coach_app = typer.Typer(no_args_is_help=True, help="Run the coaching layer")
plan_app = typer.Typer(no_args_is_help=True, help="State today's priorities (the coach judges the day against them)")
automate_app = typer.Typer(no_args_is_help=True, help="The automation backlog: list, build, dismiss")
reflect_app = typer.Typer(no_args_is_help=True, help="Daily reflection on your Claude Code usage")
app.add_typer(metric_app, name="metric")
app.add_typer(coach_app, name="coach")
app.add_typer(plan_app, name="plan")
app.add_typer(automate_app, name="automate")
app.add_typer(reflect_app, name="reflect")


def _repo_config_dir() -> Path:
    """The repo's config/ dir with the .example templates (dev/editable install)."""
    return Path(__file__).resolve().parents[3] / "config"


# ----------------------------------------------------------------------- init ---
@app.command()
def init(
    provider: str = typer.Option(
        "", help="LLM provider: claude_code|openrouter|ollama|mock (prompts if omitted)"
    ),
    force: bool = typer.Option(False, "--force", help="Overwrite existing config files"),
) -> None:
    """Scaffold ~/.config/mosaic (config.toml, redaction.toml, mosaic.env). Safe to re-run."""
    import shutil

    from .config import CONFIG_DIR, CONFIG_FILE, ENV_FILE

    s = get_settings()

    choices = {"1": "claude_code", "2": "openrouter", "3": "ollama", "4": "mock"}
    if not provider:
        typer.echo("Which LLM provider should the coach use?")
        typer.echo("  1) claude_code — your Claude subscription (recommended, no API key)")
        typer.echo("  2) openrouter  — cloud API (needs OPENROUTER_API_KEY)")
        typer.echo("  3) ollama      — local models on this machine")
        typer.echo("  4) mock        — offline, no LLM (for trying it out)")
        provider = choices.get(typer.prompt("Choose [1-4]", default="1").strip(), "claude_code")
    typer.echo(f"\nProvider: {provider}\n")

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    examples = _repo_config_dir()

    def place(example_name: str, dest: Path) -> None:
        if dest.exists() and not force:
            typer.echo(f"  keep   {dest}  (already exists)")
            return
        src = examples / example_name
        if src.exists():
            shutil.copy(src, dest)
            typer.echo(f"  write  {dest}")
        else:
            typer.echo(f"  skip   {dest}  (no template at {src})")

    place("config.toml.example", CONFIG_FILE)
    place("redaction.toml.example", s.redaction_path)

    if ENV_FILE.exists() and not force:
        typer.echo(f"  keep   {ENV_FILE}  (already exists)")
    else:
        body = [
            "# Mosaic environment — loaded by the backend and coach.",
            f"MOSAIC_LLM_PROVIDER={provider}",
        ]
        if provider == "openrouter":
            body += ["", "# Paste your OpenRouter key (keep this file private, chmod 600):",
                     "OPENROUTER_API_KEY="]
        ENV_FILE.write_text("\n".join(body) + "\n")
        ENV_FILE.chmod(0o600)
        typer.echo(f"  write  {ENV_FILE}")

    s.ensure_dirs()
    typer.echo("\nConfig ready. Run `mosaic doctor` to verify, or open http://127.0.0.1:6969")
    if provider == "claude_code":
        typer.echo("Sign in once with:  claude auth login")
    elif provider == "openrouter":
        typer.echo(f"Add your API key to: {ENV_FILE}")


# --------------------------------------------------------------------- doctor ---
@app.command()
def doctor() -> None:
    """Health checklist of the local setup."""
    import httpx

    from .config import CONFIG_FILE, ENV_FILE

    s = get_settings()
    ok = "\033[32m✓\033[0m"
    bad = "\033[31m✗\033[0m"
    warn = "\033[33m•\033[0m"

    typer.echo("Mosaic doctor")
    typer.echo(f"  host {s.hostname} · provider {s.llm_provider} (model {s.active_profile().model})\n")

    # --- config files ---
    for label, path in [("config.toml", CONFIG_FILE), ("mosaic.env", ENV_FILE),
                        ("redaction.toml", s.redaction_path)]:
        mark = ok if path.exists() else warn
        note = "" if path.exists() else "  (run `mosaic init`)"
        typer.echo(f"  {mark} {label}{note}")
    active = s.redaction_path.exists()
    typer.echo(f"  {ok if active else warn} redaction {'active' if active else 'OFF — activity is unfiltered'}")

    # --- services / reachability ---
    def http(label: str, url: str, want_json: bool = False):
        try:
            r = httpx.get(url, timeout=2.0)
            typer.echo(f"  {ok} {label} (HTTP {r.status_code})")
            return r.json() if want_json else True
        except Exception as exc:  # noqa: BLE001
            typer.echo(f"  {bad} {label}: {exc}")
            return None

    info = http("ActivityWatch :5600", f"{s.aw_url}/api/0/info")
    buckets = http("  buckets", f"{s.aw_url}/api/0/buckets/", want_json=True) if info else None
    if buckets is not None:
        have = [b for b in buckets if "watcher-window" in b or "watcher-afk" in b]
        mark = ok if have else warn
        typer.echo(f"  {mark} window/afk buckets: {len(have)} found"
                   f"{'' if have else '  (is the watcher running?)'}")

    # --- provider readiness ---
    if s.llm_provider == "openrouter":
        key = s.active_profile().resolved_key()
        good = key not in ("MISSING_KEY", "not-needed")
        typer.echo(f"  {ok if good else bad} OPENROUTER_API_KEY {'set' if good else 'NOT set'}")
    elif s.llm_provider == "ollama":
        http("ollama :11434", "http://127.0.0.1:11434/api/tags")
    elif s.llm_provider == "claude_code":
        try:
            import json as _json
            import subprocess
            env = {k: v for k, v in os.environ.items()
                   if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
            out = subprocess.run(["claude", "auth", "status"], capture_output=True,
                                 text=True, timeout=10, env=env)
            logged_in = out.returncode == 0 and _json.loads(out.stdout or "{}").get("loggedIn")
            typer.echo(f"  {ok if logged_in else bad} claude subscription "
                       f"{'signed in' if logged_in else 'NOT signed in — run `claude auth login`'}")
        except FileNotFoundError:
            typer.echo(f"  {bad} claude CLI not found — install Claude Code")
        except Exception as exc:  # noqa: BLE001
            typer.echo(f"  {warn} claude auth status unavailable: {exc}")

    # --- frontend build ---
    dist = Path(__file__).resolve().parents[3] / "frontend" / "dist" / "index.html"
    typer.echo(f"  {ok if dist.exists() else warn} frontend build"
               f"{'' if dist.exists() else '  (run `npm run build` in frontend/)'}")


# ----------------------------------------------------------------------- seed ---
@app.command()
def seed(
    date: str = typer.Option("today", help="Most recent day to seed"),
    days: int = typer.Option(1, help="How many days back to seed"),
    url: str = typer.Option(None, help="Target AW url (default: testing store 5666)"),
) -> None:
    """Inject realistic synthetic days into the testing store."""
    from .seed import seed as do_seed

    s = get_settings()
    info = do_seed(s, day=_parse_day(date), days=days, url=url)
    typer.echo(f"Seeded {info['days']} days ({info['window']} window + {info['web']} web events) "
               f"through {info['through']} into {info['url']}")


# --------------------------------------------------------------------- metric ---
@metric_app.command("define")
def metric_define(
    id: str = typer.Argument(..., help="Metric id, e.g. mood"),
    type: str = typer.Option("scale", help="scale | toggle | count | text"),
    prompt: str = typer.Option("", help="Human prompt shown when logging"),
    min: float = typer.Option(None),
    max: float = typer.Option(None),
) -> None:
    from .ingest import metrics

    s = get_settings()
    bid = metrics.define(s, id=id, type=type, prompt=prompt, min=min, max=max)
    typer.echo(f"Defined metric '{id}' ({type}) -> bucket {bid}")


@metric_app.command("log")
def metric_log(
    id: str = typer.Argument(...),
    value: str = typer.Argument(...),
    note: str = typer.Option(None),
    at: str = typer.Option(None, help="ISO timestamp (default: now)"),
) -> None:
    from .ingest import metrics

    s = get_settings()
    res = metrics.log(s, id=id, value=value, note=note, at=at)
    typer.echo(f"Logged {res['metric']}={res['value']} at {res['at']}")


@metric_app.command("list")
def metric_list() -> None:
    from .ingest import metrics

    s = get_settings()
    defs = metrics.list_defs(s)
    if not defs:
        typer.echo("No metrics defined. Try: mosaic metric define mood --type scale --min 1 --max 5")
        return
    for d in defs:
        typer.echo(f"  {d['id']:14} {d['type']:8} {d.get('prompt') or ''}")


# ----------------------------------------------------------------------- plan ---
@plan_app.command("set")
def plan_set(
    priorities: str = typer.Argument(..., help='Semicolon-separated priorities, e.g. "ship risks proto; 2 sourcing emails"'),
    date: str = typer.Option("today", help="Day the plan applies to"),
    note: str = typer.Option(None, help="Optional free-form context"),
) -> None:
    """State what you want to get done — the evening coach judges the day against this."""
    from .store import repo

    items = [p.strip() for p in priorities.split(";") if p.strip()]
    if not items:
        typer.echo("No priorities given.")
        raise typer.Exit(1)
    s = get_settings()
    plan = repo.set_plan(s, _parse_day(date), items, note=note)
    typer.echo(f"Plan for {plan['date']}:")
    for i, p in enumerate(plan["priorities"], 1):
        typer.echo(f"  {i}. {p}")


@plan_app.command("show")
def plan_show(date: str = typer.Option("today", help="Day to show")) -> None:
    from .store import repo

    s = get_settings()
    plan = repo.get_plan(s, _parse_day(date))
    if plan is None:
        typer.echo('No plan set. Try: mosaic plan set "priority one; priority two"')
        return
    typer.echo(f"Plan for {plan['date']}:")
    for i, p in enumerate(plan["priorities"], 1):
        typer.echo(f"  {i}. {p}")
    if plan.get("note"):
        typer.echo(f"  Note: {plan['note']}")


# ---------------------------------------------------------------------- coach ---
@coach_app.command("run")
def coach_run(
    date: str = typer.Option("today", help="Day to analyze"),
    provider: str = typer.Option(None, help="Override provider: claude_code | openrouter | ollama | mock"),
    horizon: str = typer.Option("day", help="day | week (week reviews the 7 days ending at --date)"),
    aw_url: str = typer.Option(None, help="Read from this AW url (default: live 5600)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print redacted DayContext, no LLM call"),
) -> None:
    """Pull a day, redact, run the LLM, and persist summary + projects + automation."""
    from .coaching import pipeline
    from .coaching.llm import LLMError

    s = get_settings()
    day = _parse_day(date)

    try:
        if horizon == "week":
            result = pipeline.run_week(day, s, provider=provider)
        else:
            result = pipeline.run(day, s, provider=provider, aw_url=aw_url, dry_run=dry_run)
    except LLMError as exc:
        typer.echo(f"[error] LLM provider failed — nothing persisted: {exc}", err=True)
        raise typer.Exit(1) from exc

    if dry_run and horizon != "week":
        typer.echo(result.context.model_dump_json(indent=2))
        typer.echo(f"\n[redaction] dropped={result.audit.dropped} masked={result.audit.masked}")
        return

    out = result.output
    assert out is not None
    typer.echo(f"[{result.provider}:{result.model}] {result.latency_ms} ms")
    typer.echo(f"  {out.narrative.headline}")
    if out.narrative.commitment_check:
        cc = out.narrative.commitment_check
        typer.echo(f"  commitment: {cc.verdict} — {cc.recommendation}")
    if out.narrative.recommendation:
        typer.echo(f"  next: {out.narrative.recommendation}")
    typer.echo(f"  projects: {len(out.projects.projects)}  |  automation candidates: {len(out.automation.candidates)}")
    typer.echo(f"  redaction: dropped={result.audit.dropped} masked={result.audit.masked}")
    if result.export_path:
        typer.echo(f"  exported: {result.export_path}")


# --------------------------------------------------------------------- reflect ---
@reflect_app.command("run")
def reflect_run(
    date: str = typer.Option("today", help="Day to reflect on"),
    provider: str = typer.Option(None, help="Override provider: claude_code | openrouter | ollama | mock"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print the computed digest (exactly what would be sent), no LLM call"),
) -> None:
    """Analyze the day's Claude Code sessions and generate an AI-collaboration reflection."""
    from .coaching.llm import LLMError
    from .reflect import pipeline as reflect_pipeline

    s = get_settings()
    if not s.config.reflect.enabled and not dry_run:
        typer.echo("Reflect is disabled in config (reflect.enabled = false). Nothing to do.")
        raise typer.Exit(0)
    day = _parse_day(date)

    try:
        result = reflect_pipeline.run_reflect(day, s, provider=provider, dry_run=dry_run)
    except LLMError as exc:
        typer.echo(f"[error] LLM provider failed — nothing persisted: {exc}", err=True)
        raise typer.Exit(1) from exc

    if dry_run:
        typer.echo(result.context.model_dump_json(indent=2))
        typer.echo(f"\n[privacy] prompt excerpts included: {result.context.prompt_text_included} "
                   f"({len(result.context.prompt_samples)} samples, {result.context.omitted_samples} "
                   "dropped by denylist)")
        return

    out = result.output
    assert out is not None
    typer.echo(f"[{result.provider}:{result.model}] {result.latency_ms} ms")
    typer.echo(f"  {out.headline}")
    for a in out.collaboration_style:
        typer.echo(f"  {a.dimension:12} {a.rating}")
    for tip in out.automation_tips:
        typer.echo(f"  → [{tip.feature}] {tip.tip}")


@reflect_app.command("show")
def reflect_show(date: str = typer.Option(None, help="Day to show (default: latest)")) -> None:
    """Print a stored reflection."""
    import json as _json

    from .store import repo

    s = get_settings()
    row = repo.get_reflect_run(s, _parse_day(date) if date else None)
    if row is None:
        typer.echo("No reflection yet. Try: mosaic reflect run")
        raise typer.Exit(1)
    out = _json.loads(row["output_json"] or "{}")
    typer.echo(f"{row['date']}  [{row['provider']}:{row['model']}]")
    typer.echo(f"  {out.get('headline', '')}")
    typer.echo(f"  {out.get('summary_markdown', '')}")
    if out.get("reflective_question"):
        typer.echo(f"  ? {out['reflective_question']}")


# -------------------------------------------------------------------- automate ---
@automate_app.command("list")
def automate_list(all: bool = typer.Option(False, "--all", help="Include dismissed entries")) -> None:
    """Show the persistent automation backlog with lifecycle status."""
    from .store import repo

    s = get_settings()
    backlog = repo.list_automation_backlog(s, include_dismissed=all)
    if not backlog:
        typer.echo("Backlog empty — candidates appear after coaching runs.")
        return
    for b in backlog:
        marker = {"new": " ", "accepted": "→", "built": "✔", "dismissed": "✗"}.get(b["status"], "?")
        typer.echo(f"  {marker} [{b['days_seen']}d] {b['workflow_key']}")
        typer.echo(f"      {b['workflow_name']} ({b['status']}, last seen {b['last_seen']})")
        if b["built_path"]:
            typer.echo(f"      script: {b['built_path']}")


@automate_app.command("build")
def automate_build(
    workflow_key: str = typer.Argument(..., help="Key from `mosaic automate list`"),
    provider: str = typer.Option(None, help="Override LLM provider"),
) -> None:
    """Have the LLM write a real script for this workflow (saved for review, never executed)."""
    from .coaching import automate

    s = get_settings()
    typer.echo(f"Drafting automation for '{workflow_key}' via {s.active_profile(provider).name}...")
    info = automate.build(s, workflow_key, provider=provider)
    typer.echo(f"  script: {info['script_path']}")
    typer.echo(f"  notes:  {info['draft_path']}")
    typer.echo("Review before running — nothing has been executed.")


@automate_app.command("dismiss")
def automate_dismiss(workflow_key: str = typer.Argument(...)) -> None:
    """Drop a candidate from the backlog (it will stop being suggested)."""
    from .store import repo

    s = get_settings()
    if repo.set_automation_status(s, workflow_key, "dismissed"):
        typer.echo(f"Dismissed '{workflow_key}'.")
    else:
        typer.echo(f"No candidate with key '{workflow_key}'.")
        raise typer.Exit(1)


# ----------------------------------------------------------------------- nudge ---
@app.command()
def nudge(date: str = typer.Option("today", help="Day to check (for testing)")) -> None:
    """Midday check-in: desktop notification of hours so far vs. today's stated plan."""
    from . import nudge as nudge_mod

    s = get_settings()
    res = nudge_mod.send(s, _parse_day(date))
    if res["sent"]:
        typer.echo(f"Nudged: {res['summary']}")
    else:
        typer.echo(f"Not sent: {res['reason']}")
        if res.get("body"):
            typer.echo(res["body"])


# --------------------------------------------------------------------- rollup ---
@app.command()
def rollup(
    days: int = typer.Option(30, help="How many days back to (re)compute and finalize"),
) -> None:
    """Backfill the day-summary rollups so stats / trends read from SQL, not raw events."""
    from .store import rollups as rollup_store

    s = get_settings()
    today = Date.today()
    start = today - timedelta(days=days - 1)
    rollup_store.ensure_range(s, start, today)
    rows = rollup_store.get_range(s, start, today)
    finalized = sum(1 for r in rows if r["finalized"])
    typer.echo(f"Rolled up {len(rows)} days ({start} → {today}); {finalized} finalized.")


# --------------------------------------------------------------------- capture ---
@app.command()
def capture(
    interval: int = typer.Option(None, help="Seconds between captures (default: config)"),
) -> None:
    """Run the screen capture watcher (AT-SPI + OCR → AW bucket)."""
    import logging

    from .capture.screen import run_loop

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    s = get_settings()
    if not s.config.capture.screen.enabled:
        typer.echo("Screen capture disabled in config (capture.screen.enabled = false). Nothing to do.")
        raise typer.Exit(0)
    interval = interval if interval is not None else s.config.capture.screen.interval_seconds
    run_loop(s.aw_url, s.hostname, interval=interval)


# ---------------------------------------------------------------------- serve ---
@app.command()
def serve(host: str = "127.0.0.1", port: int = 6969) -> None:
    """Run the FastAPI backend."""
    import uvicorn

    uvicorn.run("mosaic.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()

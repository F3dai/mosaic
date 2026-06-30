"""Mosaic command line — `mosaic <command>`."""

from __future__ import annotations

from datetime import date as Date
from datetime import timedelta

import typer
from dateutil import parser as dtparser

from .config import get_settings

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Mosaic — personal activity intelligence")
metric_app = typer.Typer(no_args_is_help=True, help="Define and log custom metrics")
coach_app = typer.Typer(no_args_is_help=True, help="Run the coaching layer")
app.add_typer(metric_app, name="metric")
app.add_typer(coach_app, name="coach")


def _parse_day(value: str) -> Date:
    v = value.strip().lower()
    if v in ("today", "now"):
        return Date.today()
    if v == "yesterday":
        return Date.today() - timedelta(days=1)
    return dtparser.isoparse(value).date()


# --------------------------------------------------------------------- doctor ---
@app.command()
def doctor() -> None:
    """Health checklist of the local pipeline."""
    import httpx

    s = get_settings()
    typer.echo("Mosaic doctor")
    typer.echo(f"  hostname:     {s.hostname}")
    typer.echo(f"  llm provider: {s.llm_provider} (model {s.active_profile().model})")

    def check(label: str, url: str) -> None:
        try:
            r = httpx.get(url, timeout=2.0)
            typer.echo(f"  [ok]   {label}: HTTP {r.status_code}")
        except Exception as exc:  # noqa: BLE001
            typer.echo(f"  [down] {label}: {exc}")

    check("activitywatch (5600)", f"{s.aw_url}/api/0/info")
    check("ollama (11434)", "http://127.0.0.1:11434/api/tags")
    key = s.active_profile().resolved_key()
    state = "set" if key not in ("MISSING_KEY", "not-needed") else "NOT set"
    typer.echo(f"  OPENROUTER_API_KEY: {state}")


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


# ---------------------------------------------------------------------- coach ---
@coach_app.command("run")
def coach_run(
    date: str = typer.Option("today", help="Day to analyze"),
    provider: str = typer.Option(None, help="Override provider: openrouter | ollama | mock"),
    aw_url: str = typer.Option(None, help="Read from this AW url (default: live 5600)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print redacted DayContext, no LLM call"),
) -> None:
    """Pull a day, redact, run the LLM, and persist summary + projects + automation."""
    from .coaching import pipeline

    s = get_settings()
    day = _parse_day(date)
    result = pipeline.run(day, s, provider=provider, aw_url=aw_url, dry_run=dry_run)

    if dry_run:
        typer.echo(result.context.model_dump_json(indent=2))
        typer.echo(f"\n[redaction] dropped={result.audit.dropped} masked={result.audit.masked}")
        return

    out = result.output
    assert out is not None
    typer.echo(f"[{result.provider}:{result.model}] {result.latency_ms} ms")
    typer.echo(f"  {out.narrative.headline}")
    typer.echo(f"  projects: {len(out.projects.projects)}  |  automation candidates: {len(out.automation.candidates)}")
    typer.echo(f"  redaction: dropped={result.audit.dropped} masked={result.audit.masked}")
    if result.export_path:
        typer.echo(f"  exported: {result.export_path}")


# ---------------------------------------------------------------------- serve ---
@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run the FastAPI backend."""
    import uvicorn

    uvicorn.run("mosaic.api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()

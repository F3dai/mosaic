"""Orchestrate one coaching run end to end."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date as Date

from ..aw.client import AW
from ..config import Settings, get_settings
from ..store import markdown, repo
from .aggregate import build_day_context
from .llm import LLMClient
from .prompts import build
from .redaction import RedactionAudit, load_denylist, scrub
from .schemas import CoachingOutput, DayContext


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

    aw = AW(aw_url or settings.aw_url, name="mosaic-coach")
    context = build_day_context(aw, settings, day)

    denylist = load_denylist(settings.redaction_path)
    scrubbed, audit = scrub(context, denylist, send_title_samples=settings.send_title_samples)

    if dry_run:
        return RunResult(context=scrubbed, audit=audit, output=None)

    profile = settings.active_profile(provider)
    system, user = build(horizon, scrubbed)
    client = LLMClient(profile)

    t0 = time.time()
    output = client.complete(system=system, user=user, schema=CoachingOutput)
    latency_ms = int((time.time() - t0) * 1000)

    # Normalize the dates/horizon regardless of what the model echoed.
    output.narrative.date = day
    output.narrative.horizon = horizon
    output.projects.date = day
    output.automation.date = day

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

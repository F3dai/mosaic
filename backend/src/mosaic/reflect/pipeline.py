"""Orchestrate one Reflect run: ingest → analyze → (LLM) → persist."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date as Date

from ..coaching.llm import LLMClient
from ..config import Settings, get_settings
from ..store import repo
from .analyzer import build_context
from .ingest import ingest
from .prompts import build_reflect
from .schemas import Dimension, DimensionAssessment, ReflectContext, ReflectOutput

# Providers that keep prompt text on-machine or on the user's own subscription.
_LOCAL_PROVIDERS = {"claude_code", "ollama", "mock"}


@dataclass
class ReflectRunResult:
    context: ReflectContext
    output: ReflectOutput | None
    provider: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    run_id: int | None = None


def _gate_samples(ctx: ReflectContext, settings: Settings, provider_name: str) -> ReflectContext:
    """Apply the prompt-text privacy gate before anything is prompt-built."""
    cfg = settings.config.reflect
    allowed = cfg.include_prompt_text and (
        provider_name in _LOCAL_PROVIDERS or not cfg.prompt_text_local_only
    )
    if not allowed:
        ctx.prompt_samples = []
    ctx.prompt_text_included = bool(ctx.prompt_samples)
    return ctx


def run_reflect(
    day: Date,
    settings: Settings | None = None,
    *,
    provider: str | None = None,
    dry_run: bool = False,
    persist: bool = True,
) -> ReflectRunResult:
    settings = settings or get_settings()
    settings.ensure_dirs()

    ingest(settings)
    ctx = build_context(day, settings, max_prompt_samples=settings.config.reflect.max_prompt_samples)

    profile = settings.active_profile(provider)
    if settings.config.reflect.model and provider is None:
        profile = profile.model_copy(update={"model": settings.config.reflect.model})
    ctx = _gate_samples(ctx, settings, profile.name)

    if dry_run:
        return ReflectRunResult(context=ctx, output=None)

    system, user = build_reflect(ctx)
    client = LLMClient(profile)
    t0 = time.time()
    output = client.complete(system=system, user=user, schema=ReflectOutput)
    latency_ms = int((time.time() - t0) * 1000)

    _normalize(output, day, ctx)

    run_id = None
    if persist:
        run_id = repo.save_reflect_run(
            settings,
            date=day,
            output=output,
            ctx_json=ctx.model_dump_json(),
            provider=profile.name,
            model=profile.model,
        )
        repo.log_llm_call(
            settings, run_id=run_id, provider=profile.name, model=profile.model,
            prompt=user, response=output.model_dump_json(),
            input_tokens=None, output_tokens=None, latency_ms=latency_ms,
        )

    return ReflectRunResult(
        context=ctx, output=output, provider=profile.name, model=profile.model,
        latency_ms=latency_ms, run_id=run_id,
    )


def _normalize(output: ReflectOutput, day: Date, ctx: ReflectContext) -> None:
    """Dates and structure come from code, not from what the model echoed."""
    output.date = day
    # Exactly one assessment per dimension, in canonical order.
    wanted: list[Dimension] = ["delegation", "description", "discernment", "diligence"]
    by_dim = {a.dimension: a for a in output.collaboration_style}
    output.collaboration_style = [
        by_dim.get(d) or DimensionAssessment(dimension=d, assessment="Not enough data today.")
        for d in wanted
    ]
    if not ctx.prompt_text_included:
        output.task_types = []
    output.findings = output.findings[:2]
    output.automation_tips = output.automation_tips[:3]

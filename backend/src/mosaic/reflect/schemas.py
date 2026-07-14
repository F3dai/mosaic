"""Reflect data contracts: the deterministic context and the LLM output."""

from __future__ import annotations

from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, Field


# ------------------------------------------------------------- context (computed) ---
class PromptSample(BaseModel):
    ts: str
    project: str
    text: str  # truncated, secret-redacted at ingest time


class SecretDetection(BaseModel):
    day: str
    project: str
    kind: str  # pattern name only — the value is never stored


class ProjectActivity(BaseModel):
    project: str
    sessions: int = 0
    minutes: float = 0.0
    prompts: int = 0


class BaselineDelta(BaseModel):
    """Trailing-window average for a metric, so 'today vs your normal' is computable."""

    metric: str
    today: float
    avg_7d: float | None = None


class TrendPoint(BaseModel):
    """One day's totals within the trailing trend window."""

    date: str
    sessions: int = 0
    minutes: float = 0.0
    prompts: int = 0


class ReflectContext(BaseModel):
    date: Date
    generated_at: str = ""

    # volume / timing
    sessions: int = 0
    minutes: float = 0.0  # union of session spans
    prompts: int = 0
    assistant_msgs: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    per_project: list[ProjectActivity] = Field(default_factory=list)
    hour_histogram: dict[int, int] = Field(default_factory=dict)  # prompt count by local hour

    # style
    model_mix: dict[str, int] = Field(default_factory=dict)
    tool_histogram: dict[str, int] = Field(default_factory=dict)
    bash_command_types: dict[str, int] = Field(default_factory=dict)
    top_edited_files: list[tuple[str, int]] = Field(default_factory=list)
    autonomy_ratio: float = 0.0  # assistant msgs per user prompt
    read_edit_ratio: float | None = None  # research-first vs edit-first behaviour
    short_prompt_pct: float = 0.0  # % of prompts under 50 chars
    slash_command_counts: dict[str, int] = Field(default_factory=dict)

    # efficiency signals
    interrupts: int = 0
    tool_errors: int = 0
    tool_error_rate: float = 0.0
    compactions: int = 0
    continuations: int = 0
    duplicate_prompts: int = 0

    # today vs the trailing week
    baselines: list[BaselineDelta] = Field(default_factory=list)

    # trend window (headline stats for the hero card + usage chart)
    trend_days: int = 30
    trend: list[TrendPoint] = Field(default_factory=list)
    most_active_weekday: str | None = None
    peak_hour: int | None = None

    # privacy-sensitive
    secret_detections: list[SecretDetection] = Field(default_factory=list)
    prompt_samples: list[PromptSample] = Field(default_factory=list)
    prompt_text_included: bool = False
    omitted_samples: int = 0  # samples dropped by the redaction denylist


# ---------------------------------------------------------------- output (LLM) ---
Dimension = Literal["delegation", "description", "discernment", "diligence"]


class DimensionAssessment(BaseModel):
    dimension: Dimension
    rating: Literal["developing", "solid", "strong"] = "solid"
    assessment: str = ""
    evidence: list[str] = Field(default_factory=list)


class TaskTypeShare(BaseModel):
    name: str
    share_pct: float = 0.0
    examples: list[str] = Field(default_factory=list)


class ReflectFinding(BaseModel):
    kind: Literal["efficiency", "style", "hygiene", "strength"] = "style"
    title: str
    detail: str = ""
    evidence: list[str] = Field(default_factory=list)


class AutomationTip(BaseModel):
    """A concrete Claude Code feature the user isn't using but the evidence supports."""

    feature: str  # e.g. "CLAUDE.md", "hooks", "subagents", "skills", "/clear hygiene"
    tip: str
    why: str = ""


class ReflectOutput(BaseModel):
    date: Date
    headline: str = ""
    summary_markdown: str = ""
    collaboration_style: list[DimensionAssessment] = Field(default_factory=list)
    task_types: list[TaskTypeShare] = Field(default_factory=list)
    findings: list[ReflectFinding] = Field(default_factory=list)
    automation_tips: list[AutomationTip] = Field(default_factory=list)
    reflective_question: str = ""

"""Pydantic models: the compact DayContext fed to the LLM, and the structured
CoachingOutput it returns (narrative + project reconstruction + automation candidates)."""

from __future__ import annotations

from datetime import date as Date
from typing import Any, Literal

from pydantic import BaseModel, Field

Horizon = Literal["day", "week", "month"]


# ---------------------------------------------------------------- LLM input ---
class AppStat(BaseModel):
    app: str
    minutes: float
    title_samples: list[str] = Field(default_factory=list)


class TimelineBlock(BaseModel):
    start: str  # ISO-8601 local time
    end: str
    app: str
    title: str
    minutes: float


class DomainStat(BaseModel):
    domain: str
    minutes: float


class MetricReading(BaseModel):
    metric: str
    kind: str
    value: Any
    at: str
    note: str | None = None


class DayContext(BaseModel):
    """Everything the coaching LLM sees for one period — an aggregate, never raw events."""

    date: Date
    horizon: Horizon = "day"
    timezone: str = "local"
    total_active_minutes: float = 0.0
    apps: list[AppStat] = Field(default_factory=list)
    timeline: list[TimelineBlock] = Field(default_factory=list)
    domains: list[DomainStat] = Field(default_factory=list)
    metrics: list[MetricReading] = Field(default_factory=list)
    screenpipe_excerpts: list[str] = Field(default_factory=list)


# --------------------------------------------------------------- LLM output ---
class CategorySlice(BaseModel):
    name: str
    minutes: float
    pct: float


class DailyNarrative(BaseModel):
    date: Date
    horizon: str = "day"
    headline: str
    narrative_markdown: str
    highlights: list[str] = Field(default_factory=list)
    focus_score: int = Field(ge=0, le=100)
    total_active_minutes: float = 0.0
    categories: list[CategorySlice] = Field(default_factory=list)
    edited_by_user: bool = False


class TaskItem(BaseModel):
    task: str
    minutes: float
    evidence_apps: list[str] = Field(default_factory=list)
    evidence_titles: list[str] = Field(default_factory=list)


class Project(BaseModel):
    project: str
    confidence: float = Field(ge=0, le=1, default=0.5)
    minutes: float
    apps: list[str] = Field(default_factory=list)
    tasks: list[TaskItem] = Field(default_factory=list)


class ProjectReconstruction(BaseModel):
    date: Date
    projects: list[Project] = Field(default_factory=list)
    unassigned_minutes: float = 0.0


class AutomationEvidence(BaseModel):
    apps: list[str] = Field(default_factory=list)
    observed_sequence: list[str] = Field(default_factory=list)
    occurrences_today: int = 0
    sample_titles: list[str] = Field(default_factory=list)


class AutomationCandidate(BaseModel):
    rank: int
    workflow_name: str
    description: str
    evidence: AutomationEvidence = Field(default_factory=AutomationEvidence)
    est_reclaimed_minutes_per_day: float = 0.0
    suggested_tool: str = ""
    suggested_script_sketch: str = ""
    effort: Literal["low", "medium", "high"] = "medium"
    confidence: float = Field(ge=0, le=1, default=0.5)


class AutomationCandidates(BaseModel):
    date: Date
    candidates: list[AutomationCandidate] = Field(default_factory=list)


class CoachingOutput(BaseModel):
    """The single structured object a coaching run produces."""

    narrative: DailyNarrative
    projects: ProjectReconstruction
    automation: AutomationCandidates

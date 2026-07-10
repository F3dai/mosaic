"""Coaching *output* models: the structured CoachingOutput a run produces
(narrative + project reconstruction + automation candidates).

The *input* side (DayContext and its pieces) lives in ``mosaic.schemas`` and is
re-exported here so existing ``from .schemas import DayContext`` imports keep working.
"""

from __future__ import annotations

from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, Field

# Re-export the domain input models (backward-compatible surface).
from ..schemas import (  # noqa: F401
    AppStat,
    ClaudeSession,
    DayContext,
    DomainStat,
    Horizon,
    MetricReading,
    TimelineBlock,
    WorkSession,
)


# --------------------------------------------------------------- LLM output ---
class CategorySlice(BaseModel):
    name: str
    minutes: float
    pct: float


class PlanReviewItem(BaseModel):
    """The coach's verdict on one stated priority from the day's plan."""

    priority: str
    verdict: Literal["done", "partial", "untouched"] = "untouched"
    minutes: float = 0.0
    note: str = ""


class CommitmentCheck(BaseModel):
    """The coach's judgment of whether yesterday's recommendation was followed."""

    recommendation: str
    verdict: Literal["kept", "partial", "missed", "unclear"] = "unclear"
    note: str = ""


class DailyNarrative(BaseModel):
    date: Date
    horizon: str = "day"
    headline: str
    narrative_markdown: str
    highlights: list[str] = Field(default_factory=list)
    focus_score: int = Field(ge=0, le=100)
    total_active_minutes: float = 0.0
    categories: list[CategorySlice] = Field(default_factory=list)
    # The ONE concrete, checkable action for tomorrow. Persisted as a commitment
    # and evaluated by the next run (see CommitmentCheck).
    recommendation: str = ""
    plan_review: list[PlanReviewItem] = Field(default_factory=list)
    commitment_check: CommitmentCheck | None = None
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

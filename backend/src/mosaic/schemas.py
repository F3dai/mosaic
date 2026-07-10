"""Domain models for a day of aggregated activity — the ``DayContext`` fed to the
coaching LLM and consumed by the API.

These are the *input* side: an aggregate over raw events, never raw events
themselves. The coaching *output* models (narrative, projects, automation) live in
``mosaic.coaching.schemas`` and re-export these for convenience.
"""

from __future__ import annotations

from datetime import date as Date
from typing import Any, Literal

from pydantic import BaseModel, Field

Horizon = Literal["day", "week", "month"]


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


class WorkSession(BaseModel):
    """A merged block of sustained focus (consecutive same-category work)."""

    start: str
    end: str
    category: str
    minutes: float
    apps: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)


class DomainStat(BaseModel):
    domain: str
    minutes: float


class MetricReading(BaseModel):
    metric: str
    kind: str
    value: Any
    at: str
    note: str | None = None


class ClaudeSession(BaseModel):
    """A Claude Code coding session extracted from ~/.claude/projects/ transcripts."""

    project: str
    started_at: str
    ended_at: str
    minutes: float
    num_turns: int


class DayContext(BaseModel):
    """Everything the coaching LLM sees for one period — an aggregate, never raw events."""

    date: Date
    horizon: Horizon = "day"
    timezone: str = "local"
    total_active_minutes: float = 0.0
    apps: list[AppStat] = Field(default_factory=list)
    timeline: list[TimelineBlock] = Field(default_factory=list)
    sessions: list[WorkSession] = Field(default_factory=list)
    category_minutes: dict[str, float] = Field(default_factory=dict)
    domains: list[DomainStat] = Field(default_factory=list)
    metrics: list[MetricReading] = Field(default_factory=list)
    screen_excerpts: list[str] = Field(default_factory=list)
    claude_sessions: list[ClaudeSession] = Field(default_factory=list)
    claude_code_minutes: float = 0.0  # union of claude_sessions durations, deduped against overlap
    as_of: str | None = None  # last-captured-event time, set only when day == today (partial-day marker)

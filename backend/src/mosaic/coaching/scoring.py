"""Deterministic focus scoring — computed in code, not by LLM judgment.

The score is stable and comparable across days. The key departure from naive
deep-work scoring: time when Claude Code agents are running is *orchestration*,
not distraction — window switches during agent runs are discounted rather than
penalized, because polling agents is how the work actually gets done.
"""

from __future__ import annotations

from pydantic import BaseModel

from ..config import get_settings
from ..schemas import DayContext


class FocusBreakdown(BaseModel):
    """The score plus the components that produced it, for explainability."""

    score: int
    deep_minutes: float          # minutes inside work sessions >= 25 min
    deep_share: float            # deep_minutes / total_active
    longest_session_minutes: float
    switches_per_hour: float
    orchestration_share: float   # fraction of active time with a Claude agent running
    fragmentation_penalty: float  # 0..1, already discounted by orchestration

    def explain(self) -> str:
        return (
            f"{self.score}/100 — deep {self.deep_share:.0%}, "
            f"longest session {self.longest_session_minutes:.0f}m, "
            f"{self.switches_per_hour:.0f} switches/hr, "
            f"orchestration {self.orchestration_share:.0%}"
        )


# Defaults — the config layer (config.coaching) overrides these at call time,
# but the values here must equal today's behaviour when no config is present.
# Sessions at least this long count as deep work.
_DEEP_SESSION_MIN = 25.0
# Switch rates: below the floor no penalty; the penalty saturates at the ceiling.
_SWITCH_FLOOR_PER_HOUR = 6.0
_SWITCH_CEIL_PER_HOUR = 30.0
# How much of the fragmentation penalty is forgiven at 100% orchestration.
_ORCHESTRATION_DISCOUNT = 0.7


def compute_focus(ctx: DayContext) -> FocusBreakdown:
    cfg = get_settings().config.coaching
    deep_session_min = cfg.deep_session_min
    switch_ceil_per_hour = cfg.switch_ceiling_per_hour
    orchestration_discount = cfg.orchestration_discount

    total = ctx.total_active_minutes
    if total <= 0:
        return FocusBreakdown(
            score=0, deep_minutes=0.0, deep_share=0.0, longest_session_minutes=0.0,
            switches_per_hour=0.0, orchestration_share=0.0, fragmentation_penalty=0.0,
        )

    session_mins = [s.minutes for s in ctx.sessions]
    deep = sum(m for m in session_mins if m >= deep_session_min)
    deep_share = min(1.0, deep / total)
    longest = max(session_mins, default=0.0)

    orchestration_share = min(1.0, ctx.claude_code_minutes / total)

    switches = max(0, len(ctx.timeline) - 1)
    per_hour = switches / (total / 60.0)
    raw_penalty = max(
        0.0,
        min(1.0, (per_hour - _SWITCH_FLOOR_PER_HOUR) / (switch_ceil_per_hour - _SWITCH_FLOOR_PER_HOUR)),
    )
    penalty = raw_penalty * (1.0 - orchestration_discount * orchestration_share)

    # Deep-work share carries the score; sustained single sessions earn a small
    # bonus (caps at 90 min); fragmentation can cost up to half the base.
    base = 100.0 * deep_share * (1.0 - 0.5 * penalty)
    bonus = min(15.0, longest / 6.0)
    score = int(round(max(0.0, min(100.0, base + bonus))))

    return FocusBreakdown(
        score=score,
        deep_minutes=round(deep, 1),
        deep_share=round(deep_share, 3),
        longest_session_minutes=round(longest, 1),
        switches_per_hour=round(per_hour, 1),
        orchestration_share=round(orchestration_share, 3),
        fragmentation_penalty=round(penalty, 3),
    )

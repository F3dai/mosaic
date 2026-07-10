"""Per-day data sources. Each module exposes ``collect(SourceContext)`` returning
its slice of the day's facts. The aggregator composes them into a DayContext."""

from . import claude_code, metrics, screen, web, window
from .base import SourceContext, union_minutes

__all__ = ["SourceContext", "union_minutes", "window", "screen", "claude_code", "metrics", "web"]

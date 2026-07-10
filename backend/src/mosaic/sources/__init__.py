"""Per-day data sources. Each module exposes ``collect(SourceContext)`` returning
its slice of the day's facts. The aggregator composes them into a DayContext.

``READ_SOURCES`` is the registry the aggregator iterates so per-source config
toggles (``config.sources.*``) live in one place instead of scattered if-blocks.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from . import claude_code, metrics, screen, web, window
from .base import SourceContext, source_enabled, union_minutes


@dataclass(frozen=True)
class ReadSource:
    """One per-day read source: its config-toggle name, collector, and the empty
    value substituted when the source is disabled (a turned-off source is simply
    absent from the day rather than an error)."""

    name: str
    collect: Callable[[SourceContext], Any]
    default: Callable[[], Any]


# The aggregator iterates this in order. ``window`` is the timeline spine; the rest
# are additive slices. ``claude_code`` is handled separately in the aggregator: it
# is also gated by an include flag and returns a (sessions, minutes) pair.
READ_SOURCES: list[ReadSource] = [
    ReadSource("window", window.collect, window.WindowFacts),
    ReadSource("web", web.collect, list),
    ReadSource("metrics", metrics.collect, list),
    ReadSource("screen", screen.collect, list),
]

__all__ = [
    "SourceContext",
    "source_enabled",
    "union_minutes",
    "ReadSource",
    "READ_SOURCES",
    "window",
    "screen",
    "claude_code",
    "metrics",
    "web",
]

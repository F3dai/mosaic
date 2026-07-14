"""Claude Code source — reads ~/.claude/projects/ JSONL transcripts.

Each top-level session active on a day becomes a ClaudeSession with its project,
span, duration, and turn count. Only metadata leaves this module — no transcript
*content* is exposed (and so none reaches the coaching LLM).

The glob over 1000+ files is expensive, so the whole history (bounded to a recent
lookback window by file mtime) is scanned once and bucketed by day, cached on a TTL.
A range query for 30 days then costs one scan, not 30.
"""

from __future__ import annotations

import json
import os
import time as _time
from collections import defaultdict
from datetime import date as Date
from datetime import datetime
from pathlib import Path

from dateutil import parser as dtparser

from ..schemas import ClaudeSession
from .base import SourceContext, union_minutes

_LOOKBACK_DAYS = 200
_SCAN_TTL = 300.0
_scan_cache: tuple[float, dict[Date, list[ClaudeSession]]] | None = None


def collect(sctx: SourceContext) -> tuple[list[ClaudeSession], float]:
    """(sessions, claude_code_minutes) for the day. Minutes = union of session spans."""
    return sessions_and_minutes(sctx.day)


def sessions_and_minutes(day: Date) -> tuple[list[ClaudeSession], float]:
    sessions = _scan().get(day, [])
    minutes = union_minutes(
        [(dtparser.isoparse(cs.started_at), dtparser.isoparse(cs.ended_at)) for cs in sessions]
    )
    return sessions, minutes


def _scan() -> dict[Date, list[ClaudeSession]]:
    """All sessions in the lookback window, bucketed by day. Cached on a TTL."""
    global _scan_cache
    now = _time.time()
    if _scan_cache is not None and (now - _scan_cache[0]) < _SCAN_TTL:
        return _scan_cache[1]
    result = _do_scan()
    _scan_cache = (now, result)
    return result


def claude_projects_dir() -> Path:
    # Override lets demo/CI capture point this at an empty (or synthetic) dir
    # instead of always reading the real ~/.claude/projects — see docs/images/README.md.
    override = os.environ.get("MOSAIC_CLAUDE_PROJECTS_DIR")
    if override:
        return Path(override)
    return Path.home() / ".claude" / "projects"


def project_name_from_path(path: Path, claude_dir: Path | None = None) -> str:
    """Human-readable project name from a transcript path's directory slug."""
    claude_dir = claude_dir or claude_projects_dir()
    home_prefix = str(Path.home()).replace("/", "-") + "-"  # e.g. "-home-sev-"
    try:
        project_slug = path.relative_to(claude_dir).parts[0]
        if project_slug.startswith(home_prefix):
            project_slug = project_slug[len(home_prefix):]
        if project_slug.startswith("Projects-"):
            project_slug = project_slug[len("Projects-"):]
        return project_slug.replace("-", " / ").lstrip(" / ")
    except Exception:
        return path.stem


def _do_scan() -> dict[Date, list[ClaudeSession]]:
    claude_dir = claude_projects_dir()
    by_day: dict[Date, list[ClaudeSession]] = defaultdict(list)
    if not claude_dir.exists():
        return by_day

    cutoff = _time.time() - _LOOKBACK_DAYS * 86400
    for path in claude_dir.rglob("*.jsonl"):
        if "subagents" in path.parts or "workflows" in path.parts:
            continue
        try:
            if path.stat().st_mtime < cutoff:
                continue
            with open(path) as f:
                lines = [json.loads(line) for line in f if line.strip()]
        except Exception:
            continue

        project = project_name_from_path(path, claude_dir)

        # Group this file's timestamped lines by local date → one session per (file, day).
        per_day: dict[Date, list[datetime]] = defaultdict(list)
        turns_per_day: dict[Date, int] = defaultdict(int)
        for line in lines:
            ts_str = line.get("timestamp")
            if not ts_str:
                continue
            try:
                dt = dtparser.isoparse(ts_str).astimezone()
            except Exception:
                continue
            per_day[dt.date()].append(dt)
            if line.get("type") == "user":
                turns_per_day[dt.date()] += 1

        for day, times in per_day.items():
            times.sort()
            start_dt, end_dt = times[0], times[-1]
            minutes = (end_dt - start_dt).total_seconds() / 60.0
            if minutes < 1:
                continue
            by_day[day].append(ClaudeSession(
                project=project,
                started_at=start_dt.isoformat(),
                ended_at=end_dt.isoformat(),
                minutes=round(minutes, 1),
                num_turns=turns_per_day[day],
            ))

    for day in by_day:
        by_day[day].sort(key=lambda s: s.started_at)
        del by_day[day][20:]
    return by_day

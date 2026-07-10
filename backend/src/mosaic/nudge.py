"""Midday nudge — a deterministic intraday check-in, delivered as a desktop notification.

No LLM involved: this must be instant and reliable. It restates the day's stated
priorities next to where the time has actually gone so far, so course-correction
happens at 13:00 instead of being narrated at 23:30.
"""

from __future__ import annotations

import logging
import subprocess
import sys
from datetime import date as Date

from .aw.client import AW
from .coaching.aggregate import build_day_context
from .coaching.scoring import compute_focus
from .config import Settings
from .store import repo

log = logging.getLogger(__name__)

# Don't nudge on an idle day (weekend, holiday, machine barely touched).
# Fallback default; config.nudge.min_active_minutes overrides at call time.
_MIN_ACTIVE_MINUTES = 30.0


def build_message(settings: Settings, day: Date | None = None) -> tuple[str, str] | None:
    """Compose (summary, body) for the nudge, or None when there's nothing worth saying."""
    day = day or Date.today()
    with AW(settings.aw_url, name="mosaic-nudge") as aw:
        ctx = build_day_context(aw, settings, day, include_claude_sessions=True)

    total = ctx.total_active_minutes
    if total < settings.config.nudge.min_active_minutes:
        return None

    cats = sorted(ctx.category_minutes.items(), key=lambda kv: -kv[1])
    top = ", ".join(f"{n} {m / 60:.1f}h" for n, m in cats[:3])
    focus = compute_focus(ctx)

    lines = [f"{total / 60:.1f}h active so far — {top}.", f"Focus {focus.score}/100."]
    if ctx.claude_sessions:
        lines.append(f"{len(ctx.claude_sessions)} Claude agent session(s), "
                     f"{ctx.claude_code_minutes / 60:.1f}h.")

    plan = repo.get_plan(settings, day)
    if plan and plan.get("priorities"):
        lines.append("")
        lines.append("Today's priorities:")
        lines.extend(f"  • {p}" for p in plan["priorities"])
        lines.append("Still on track?")
    else:
        lines.append("")
        lines.append("No plan set today — mosaic plan set \"...\" takes 10 seconds.")

    return f"Mosaic — {total / 60:.1f}h in", "\n".join(lines)


def _notify_cmd(summary: str, body: str) -> list[str]:
    """Platform-appropriate desktop-notification command."""
    if sys.platform == "darwin":
        def esc(s: str) -> str:  # escape for the AppleScript string literal
            return s.replace("\\", "\\\\").replace('"', '\\"')
        script = f'display notification "{esc(body)}" with title "{esc(summary)}"'
        return ["osascript", "-e", script]
    return ["notify-send", "--app-name=Mosaic", "--icon=appointment-soon",
            "--expire-time=30000", summary, body]


def send(settings: Settings, day: Date | None = None) -> dict:
    """Build and deliver the nudge as a desktop notification. Returns what happened."""
    msg = build_message(settings, day)
    if msg is None:
        return {"sent": False, "reason": "not enough activity yet"}
    summary, body = msg
    cmd = _notify_cmd(summary, body)
    try:
        subprocess.run(cmd, check=True, capture_output=True, timeout=10)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        log.warning("Desktop notification failed (%s): %s", cmd[0], exc)
        return {"sent": False, "reason": f"{cmd[0]} failed: {exc}", "summary": summary, "body": body}
    return {"sent": True, "summary": summary, "body": body}

"""Turn an automation candidate into a real, reviewable script.

The nightly coach only *proposes* workflows worth automating. This module closes
the loop: given a backlog entry, it asks the LLM (headless Claude Code by default)
to write an actual script, saves it under ``~/.local/share/mosaic/automations/``,
and marks the candidate as built. Nothing is executed — the user reviews first.
"""

from __future__ import annotations

import json
import os
import platform
import re
import stat
from pathlib import Path

from ..config import Settings
from ..store import repo
from .llm import LLMClient
from .schemas import AutomationCandidate

_SYSTEM = """You are an automation engineer writing a personal script for a user on
{environment}.

You receive one observed workflow (name, description, evidence of the actual apps, window
titles, and sequences involved). Write a REAL, runnable implementation — not pseudocode:

- Prefer a single self-contained script (bash or Python). Choose whichever fits the workflow.
- Start with a comment header: what it automates, how to run it, any setup needed
  (packages, API tokens as environment variables — never hardcode secrets).
- Handle the obvious failure modes; keep it under ~150 lines.
- If the workflow genuinely cannot be scripted end to end (e.g. it needs credentials or
  human judgment mid-flow), automate the largest scriptable slice and say clearly in the
  header what remains manual.

Reply with: one short paragraph explaining the approach, then EXACTLY ONE fenced code block
containing the complete script."""


def _environment_line() -> str:
    """Describe the machine the script will run on, from the live environment."""
    system = platform.system()
    if system == "Darwin":
        parts = [f"macOS {platform.mac_ver()[0]}".strip(), "launchd available"]
    else:
        os_name = system
        try:
            os_name = platform.freedesktop_os_release().get("PRETTY_NAME", system)
        except OSError:
            pass
        parts = [os_name]
        desktop = os.environ.get("XDG_CURRENT_DESKTOP")
        session = os.environ.get("XDG_SESSION_TYPE")
        if desktop:
            parts.append(f"{desktop} on {session}" if session else desktop)
        parts.append("systemd --user available")
    shell = os.environ.get("SHELL")
    if shell:
        parts.insert(-1, Path(shell).name)
    return ", ".join(parts)


def _slug_path(settings: Settings, workflow_key: str) -> Path:
    return settings.automations_dir / workflow_key


def _extract_script(text: str) -> tuple[str, str]:
    """Pull the (language, body) of the first fenced code block; fall back to raw text."""
    m = re.search(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", text, re.DOTALL)
    if not m:
        return "", text.strip() + "\n"
    return m.group(1).lower(), m.group(2)


def _script_filename(lang: str, body: str) -> str:
    if lang in ("python", "py") or body.startswith("#!/usr/bin/env python"):
        return "run.py"
    return "run.sh"


def build(settings: Settings, workflow_key: str, *, provider: str | None = None) -> dict:
    """Generate the script for one backlog entry and persist it. Returns a summary dict."""
    row = repo.get_automation_candidate(settings, workflow_key)
    if row is None:
        raise KeyError(f"No automation candidate with key '{workflow_key}'.")
    candidate = AutomationCandidate.model_validate_json(row["latest_json"])

    user = (
        f"Observed workflow to automate:\n\n{json.dumps(candidate.model_dump(mode='json'), indent=2)}\n\n"
        f"This workflow was observed on {row['days_seen']} distinct day(s) "
        f"({row['first_seen']} → {row['last_seen']})."
    )
    profile = settings.active_profile(provider)
    automation_model = settings.config.llm.automation_model
    if automation_model:
        profile = profile.model_copy(update={"model": automation_model})
    client = LLMClient(profile)
    text = client.complete_text(system=_SYSTEM.format(environment=_environment_line()), user=user)
    if not text.strip():
        raise RuntimeError("LLM returned an empty automation draft.")

    out_dir = _slug_path(settings, workflow_key)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "draft.md").write_text(f"# {candidate.workflow_name}\n\n{text}\n")

    lang, body = _extract_script(text)
    script_path = out_dir / _script_filename(lang, body)
    script_path.write_text(body)
    script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)

    repo.set_automation_status(settings, workflow_key, "built", built_path=str(script_path))
    return {
        "workflow_key": workflow_key,
        "workflow_name": candidate.workflow_name,
        "script_path": str(script_path),
        "draft_path": str(out_dir / "draft.md"),
    }

"""Provider-agnostic LLM client.

One interface over four providers selected by config:
  - claude_code         : headless `claude -p` using the Claude Code subscription login
                          (no API key, no per-token billing) + validate/repair
  - openrouter / ollama : OpenAI-compatible chat API, JSON-object response + validate/repair
  - mock                : deterministic CoachingOutput synthesized from the DayContext
                          (no network, no spend) — the backbone of the test/dev loop.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date as Date
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..config import ProviderProfile
from ..taxonomy import categorize as _categorize
from ..util import category_slices
from .schemas import (
    AutomationCandidate,
    AutomationCandidates,
    AutomationEvidence,
    CategorySlice,
    CoachingOutput,
    CommitmentCheck,
    DailyNarrative,
    DayContext,
    Project,
    ProjectReconstruction,
    TaskItem,
)

T = TypeVar("T", bound=BaseModel)
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


class LLMError(RuntimeError):
    """Raised when the configured provider fails to produce valid output.

    Callers must treat this as a hard failure — nothing mock-derived is ever
    persisted under a real provider's name.
    """


def _extract_json(text: str, strip_think: bool) -> str:
    if strip_think:
        text = _THINK.sub("", text)
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    i, j = text.find("{"), text.rfind("}")
    if i != -1 and j != -1:
        text = text[i : j + 1]
    return text


def _claude_error_detail(proc) -> str:
    """Best error text from a failed `claude -p --output-format json` run.

    With --output-format json the CLI reports errors such as "Not logged in"
    in the JSON envelope on stdout and leaves stderr empty.
    """
    detail = (proc.stderr or "").strip()
    if detail:
        return detail
    out = (proc.stdout or "").strip()
    try:
        envelope = json.loads(out)
    except json.JSONDecodeError:
        return out or "(no output)"
    if isinstance(envelope, dict) and envelope.get("result"):
        return str(envelope["result"])
    return out or "(no output)"


class LLMClient:
    def __init__(self, profile: ProviderProfile) -> None:
        self.profile = profile

    def complete(self, *, system: str, user: str, schema: type[T], max_tokens: int = 8192) -> T:
        if self.profile.name == "mock":
            return _mock(schema, user)  # type: ignore[return-value]

        if self.profile.name == "claude_code":
            return self._complete_claude_code(system=system, user=user, schema=schema)

        from openai import OpenAI

        client = OpenAI(base_url=self.profile.base_url, api_key=self.profile.resolved_key())
        system_prompt = system + ("\n/no_think" if self.profile.strip_think else "")
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user},
        ]
        text = self._call(client, messages, max_tokens)
        try:
            return schema.model_validate_json(_extract_json(text, self.profile.strip_think))
        except (ValidationError, json.JSONDecodeError) as exc:
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Your previous reply failed validation: {exc}\n"
                        "Return ONLY a single JSON object matching the requested schema, no prose."
                    ),
                }
            )
            text = self._call(client, messages, max_tokens)
            try:
                return schema.model_validate_json(_extract_json(text, self.profile.strip_think))
            except (ValidationError, json.JSONDecodeError) as exc:
                raise LLMError(
                    f"{self.profile.name} returned invalid JSON twice: {exc}"
                ) from exc

    def complete_text(self, *, system: str, user: str, max_tokens: int = 8192) -> str:
        """Free-form text completion (no schema) — used by the automation script builder."""
        if self.profile.name == "mock":
            return "#!/usr/bin/env bash\n# mock automation draft\necho 'draft'\n"
        if self.profile.name == "claude_code":
            return self._call_claude_code(system, user)

        from openai import OpenAI

        client = OpenAI(base_url=self.profile.base_url, api_key=self.profile.resolved_key())
        resp = client.chat.completions.create(
            model=self.profile.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            temperature=0.4,
        )
        return resp.choices[0].message.content or ""

    # ------------------------------------------------------ claude_code provider ---
    def _complete_claude_code(self, *, system: str, user: str, schema: type[T]) -> T:
        """One-shot completion via headless `claude -p`, with one validate/repair retry."""
        try:
            text = self._call_claude_code(system, user)
        except RuntimeError as exc:
            raise LLMError(f"claude_code failed: {exc}") from exc

        try:
            return schema.model_validate_json(_extract_json(text, False))
        except (ValidationError, json.JSONDecodeError) as exc:
            repair = (
                f"{user}\n\n---\n\n"
                f"A previous attempt at this task failed validation: {exc}\n"
                "Return ONLY a single JSON object matching the requested schema, no prose."
            )
            try:
                text = self._call_claude_code(system, repair)
                return schema.model_validate_json(_extract_json(text, False))
            except (RuntimeError, ValidationError, json.JSONDecodeError) as exc:
                raise LLMError(
                    f"claude_code returned invalid output twice: {exc}"
                ) from exc

    def _call_claude_code(self, system: str, prompt: str) -> str:
        """Invoke `claude -p` and return the result text from its JSON envelope."""
        import os
        import subprocess

        # Strip API-key auth so the CLI uses the subscription login in ~/.claude —
        # with ANTHROPIC_API_KEY set it would silently bill per-token instead.
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
        }
        try:
            proc = subprocess.run(
                [
                    "claude", "-p", prompt,
                    "--model", self.profile.model,
                    "--system-prompt", system,
                    "--output-format", "json",
                    "--tools", "",
                    # Stops these runs writing their own transcripts into
                    # ~/.claude/projects, which Reflect would otherwise
                    # re-ingest as user activity. (--bare would be nice too,
                    # but it breaks subscription auth: "Not logged in".)
                    "--no-session-persistence",
                ],
                capture_output=True, text=True, timeout=600, env=env,
            )
        except FileNotFoundError:
            raise RuntimeError("`claude` CLI not found on PATH") from None
        except subprocess.TimeoutExpired:
            raise RuntimeError("`claude` CLI timed out after 600s") from None
        if proc.returncode != 0:
            raise RuntimeError(
                f"`claude` exited {proc.returncode}: {_claude_error_detail(proc)[:500]}"
            )
        try:
            envelope = json.loads(proc.stdout)
        except json.JSONDecodeError:
            raise RuntimeError(f"unparseable CLI output: {proc.stdout[:200]}") from None
        if envelope.get("is_error"):
            raise RuntimeError(f"CLI error result: {str(envelope.get('result'))[:500]}")
        return envelope.get("result") or ""

    def _call(self, client, messages: list[dict], max_tokens: int) -> str:
        kwargs: dict = dict(
            model=self.profile.model,
            messages=messages,
            max_tokens=max_tokens,
            temperature=0.4,
            response_format={"type": "json_object"},
        )
        if self.profile.name == "openrouter":
            # Only route to upstreams that honor response_format (G1).
            kwargs["extra_body"] = {"provider": {"require_parameters": True}}
        resp = client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""


# --------------------------------------------------------------- mock provider ---
def _mock(schema: type[BaseModel], user: str) -> BaseModel:
    if schema is not CoachingOutput:
        return schema.model_construct()
    # The user message is "<coaching preamble>\n\n---\n\n<DayContext JSON>" (see prompts.build).
    # Take the JSON tail so the mock reconstructs the real context, not the preamble.
    ctx_json = user.rpartition("\n\n---\n\n")[2] or user
    try:
        ctx = DayContext.model_validate_json(ctx_json)
    except Exception:  # noqa: BLE001
        ctx = None
    out = _mock_from_ctx(ctx)
    # Mirror the coaching contract so the accountability loop is testable offline:
    # echo back a commitment verdict when the preamble carried one.
    m = re.search(r"YESTERDAY'S COMMITMENT[^\n]*\n\s*\"(.+?)\"", user)
    if m:
        out.narrative.commitment_check = CommitmentCheck(
            recommendation=m.group(1), verdict="unclear",
            note="Mock provider cannot judge follow-through.",
        )
    return out


def _mock_from_ctx(ctx: DayContext | None) -> CoachingOutput:
    day = ctx.date if ctx else Date.today()
    if ctx is None or not ctx.apps:
        return CoachingOutput(
            narrative=DailyNarrative(
                date=day,
                headline="Quiet day",
                narrative_markdown="No tracked activity for this day yet.",
                focus_score=0,
                total_active_minutes=0.0,
            ),
            projects=ProjectReconstruction(date=day),
            automation=AutomationCandidates(date=day),
        )

    total = ctx.total_active_minutes or sum(a.minutes for a in ctx.apps) or 1.0
    cats: dict[str, float] = defaultdict(float)
    for a in ctx.apps:
        cats[_categorize(a.app)] += a.minutes
    categories = [CategorySlice(**s) for s in category_slices(dict(cats), total)]
    top = ctx.apps[0]
    hours = round(total / 60, 1)
    headline = f"{hours}h active — most time in {top.app}"[:80]
    narrative = (
        f"You were active for about **{hours} hours**, led by **{top.app}** "
        f"({top.minutes:.0f} min)."
        + (f" Biggest category: {categories[0].name}." if categories else "")
    )
    highlights = [f"{a.app}: {a.minutes:.0f} min" for a in ctx.apps[:3]]
    fragmentation = max(0, len(ctx.timeline) - len(ctx.apps))
    focus = max(0, min(100, 100 - 6 * fragmentation))
    recommendation = f"Start tomorrow with 90 uninterrupted minutes in {top.app} before opening comms."

    projects = [
        Project(
            project=f"{_categorize(a.app)}: {a.app}",
            confidence=0.5,
            minutes=a.minutes,
            apps=[a.app],
            tasks=[
                TaskItem(
                    task=(a.title_samples[0] if a.title_samples else f"Worked in {a.app}"),
                    minutes=a.minutes,
                    evidence_apps=[a.app],
                    evidence_titles=a.title_samples[:2],
                )
            ],
        )
        for a in ctx.apps[:3]
    ]

    candidates: list[AutomationCandidate] = []
    for a in (x for x in ctx.apps if len(x.title_samples) >= 2):
        candidates.append(
            AutomationCandidate(
                rank=len(candidates) + 1,
                workflow_name=f"Repeated work in {a.app}",
                description=f"You moved through {len(a.title_samples)} similar views in {a.app}.",
                evidence=AutomationEvidence(
                    apps=[a.app],
                    observed_sequence=a.title_samples[:3],
                    occurrences_today=len(a.title_samples),
                    sample_titles=a.title_samples[:3],
                ),
                est_reclaimed_minutes_per_day=round(a.minutes * 0.2, 1),
                suggested_tool="script / CLI",
                suggested_script_sketch=f"# automate the repetitive step in {a.app}",
                effort="medium",
                confidence=0.4,
            )
        )
        if len(candidates) >= 3:
            break

    return CoachingOutput(
        narrative=DailyNarrative(
            date=day,
            headline=headline,
            narrative_markdown=narrative,
            highlights=highlights,
            focus_score=focus,
            total_active_minutes=round(total, 1),
            categories=categories,
            recommendation=recommendation,
        ),
        projects=ProjectReconstruction(date=day, projects=projects),
        automation=AutomationCandidates(date=day, candidates=candidates),
    )

"""Horizon-parameterized coaching prompts."""

from __future__ import annotations

import sys
from functools import lru_cache

from dateutil import parser as dtparser

from ..config import CONFIG_DIR
from .schemas import CoachingOutput, DayContext

_SYSTEM = """You are Mosaic, a personal coach over someone's own computer activity.
You receive an aggregated summary of one {horizon} — apps used, a chronological timeline,
merged work sessions, browser domains, Claude Code coding sessions, and any self-logged metrics —
plus, when available: the person's STATED PRIORITIES for the day, YESTERDAY'S COMMITMENT
(the one action the previous run recommended), and the known AUTOMATION BACKLOG.

Your job is NOT to just summarize what happened. Your job is to COACH:
- Judge the day against the person's stated priorities, not against generic productivity ideals
- Hold them accountable: did they follow yesterday's recommendation? Say so plainly
- End with exactly ONE concrete recommendation for tomorrow — specific, checkable, small
- Name real projects and tasks — never say "used Chrome", say what they were building
- This person orchestrates multiple Claude Code agents. Window switching while agents run is
  HOW they work, not distraction — judge orchestration by agent throughput and whether
  foreground time was intentional, not by switch counts.

Produce ONE JSON object with exactly these top-level keys: "narrative", "projects", "automation".

narrative (object):
  - date (YYYY-MM-DD), horizon ("{horizon}")
  - headline: <=80 chars — the single most important thing about today, plain and specific
  - narrative_markdown: 3-6 sentences, second person, about HOW the day went (not just WHAT).
    Lead with the verdict on the stated priorities when a plan is present. Mention the longest
    unbroken session and whether Claude agent sessions align with window activity. Be direct.
    If a YESTERDAY comparison block is present, include ONE explicit comparing sentence.
  - highlights: 3-5 short strings — mix of wins AND friction points
  - focus_score: integer 0-100. A COMPUTED FOCUS SCORE is provided in the context —
    copy it verbatim. Do NOT invent your own number.
  - total_active_minutes: number
  - categories: list of {{name, minutes, pct}} — use the fine-grained categories (AI, Comms, Design,
    Coding, Docs, Browsing, Other), not just "Browsing" for everything Chrome touches.
  - recommendation: REQUIRED. Exactly ONE concrete action for tomorrow, <=140 chars, checkable
    against activity data (e.g. "Block 10:00-12:00 for the risks prototype before opening Slack").
    Never generic ("focus more"). It becomes a tracked commitment the next run must judge.
  - plan_review: ONLY if a TODAY'S PRIORITIES block is present — one entry per stated priority:
    {{priority (verbatim), verdict("done"|"partial"|"untouched"), minutes, note}}. Estimate minutes
    from the timeline/sessions/claude_sessions evidence. Omit or [] when no plan was stated.
  - commitment_check: ONLY if a YESTERDAY'S COMMITMENT block is present:
    {{recommendation (verbatim), verdict("kept"|"partial"|"missed"|"unclear"), note}}.
    Judge honestly from the evidence; "unclear" only when the data genuinely can't tell.

projects (object):
  - date, projects: list of {{project, confidence(0-1), minutes, apps[], tasks[]}} where each task is
    {{task, minutes, evidence_apps[], evidence_titles[]}}. Cross-reference claude_sessions to fill in
    WHAT was coded, not just which terminal was open.
  - Tasks must be foreground-evidenced. Background agent time with no foreground evidence belongs
    in the project's minutes but must NOT produce a task entry — never emit filler tasks like
    "background agent work, no window title captured".
  - unassigned_minutes: number

automation (object):
  - date, candidates: ranked list of repeated multi-step workflows worth automating. Each:
    {{rank, workflow_name, description, evidence:{{apps[], observed_sequence[], occurrences_today,
    sample_titles[]}}, est_reclaimed_minutes_per_day, suggested_tool, suggested_script_sketch,
    effort("low"|"medium"|"high"), confidence(0-1)}}
  If an AUTOMATION BACKLOG block is present and today's workflow matches an entry, you MUST
  reuse that entry's workflow_name EXACTLY, character for character — recurrence tracking keys
  on the name. Coin a new name only for a genuinely new workflow.
  evidence.sample_titles is MANDATORY and must be copied VERBATIM from the timeline or sessions
  JSON below — never invent a title. If you cannot cite at least one real window title as evidence,
  drop the candidate; a generic suggestion with no evidence is worse than fewer candidates.
  Look especially at: repetitive tab switching, manual copy-paste between tools, sequences that
  appear in Claude Code sessions (terminal + browser + same file repeatedly). Minimum 2 candidates
  when evidence supports it — do not pad with unsupported ones.

Return only the JSON object. No markdown fences, no commentary."""


_WEEK_SYSTEM = """You are Mosaic, a personal coach reviewing ONE WEEK of someone's computer activity.
You receive seven days of summarized data: rollup numbers per day (active minutes, focus score,
category mix, session shape, Claude Code agent time), each day's stored headline, the plans the
person stated, and the commitment ledger — the one recommendation each daily run issued and
whether it was kept.

Days are noisy; your job is to find the week's signal and prescribe ONE change:
- What got sustained attention across the week, and what chronically fragmented?
- Which patterns repeat (late starts, afternoon fragmentation, comms-heavy mornings)?
- How did the person do against their own stated plans and commitments? Be honest —
  a week of "missed" commitments means the recommendations were wrong-sized, say so.
- This person orchestrates Claude Code agents; judge orchestration-heavy days by agent
  throughput, not window-switch counts.

Produce ONE JSON object with exactly these top-level keys: "narrative", "projects", "automation".

narrative (object):
  - date (the week's last day, YYYY-MM-DD), horizon ("week")
  - headline: <=80 chars — the week's single most important pattern
  - narrative_markdown: 4-8 sentences, second person. The week's shape, the strongest and
    weakest day and why, the commitment track record, one pattern the person likely hasn't noticed.
  - highlights: 3-5 short strings spanning the week
  - focus_score: the WEEK AVERAGE FOCUS provided in the context — copy it verbatim
  - total_active_minutes: 0 and categories: [] — these are filled in from stored data, skip them
  - recommendation: REQUIRED. Exactly ONE structural change for next week, <=140 chars,
    checkable (a schedule change, a rule, a standing block — not "focus more").
  - plan_review: [], commitment_check: null (week runs don't fill these)

projects (object): {{"date": <same date>, "projects": [], "unassigned_minutes": 0}}
automation (object): {{"date": <same date>, "candidates": []}}

Return only the JSON object. No markdown fences, no commentary."""


# --- User-overridable system prompts -------------------------------------------------
# A user may drop <name>.md into ~/.config/mosaic/prompts/ to replace a baked-in system
# prompt. Names map to the constants above. Overrides are read once per process (presence
# is checked on the first build()/build_week() call). The day prompt is still .format()ed
# with {horizon}, so overrides must keep that placeholder and double any literal JSON brace
# as {{ }} — an override that would raise on .format() is warned about once and ignored.
_PROMPTS_DIR = CONFIG_DIR / "prompts"
_PROMPT_DEFAULTS: dict[str, str] = {"day_system": _SYSTEM, "week_system": _WEEK_SYSTEM}
_warned_prompts: set[str] = set()


@lru_cache(maxsize=None)
def _load_prompt_template(name: str) -> str:
    """Return the <name>.md override contents if present and non-empty, else the built-in."""
    default = _PROMPT_DEFAULTS[name]
    path = _PROMPTS_DIR / f"{name}.md"
    try:
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            if text.strip():
                return text
    except OSError as exc:  # unreadable override should never break a coach run
        if name not in _warned_prompts:
            _warned_prompts.add(name)
            print(f"mosaic: could not read prompt override {path} ({exc}); using built-in.",
                  file=sys.stderr)
    return default


def _system_prompt(name: str, **fmt: str) -> str:
    """Load a (possibly overridden) system prompt. When ``fmt`` is given the template is
    ``str.format``-ed; a bad override that KeyErrors/etc. falls back to the built-in once."""
    template = _load_prompt_template(name)
    if not fmt:
        return template
    try:
        return template.format(**fmt)
    except (KeyError, IndexError, ValueError) as exc:
        if name not in _warned_prompts:
            _warned_prompts.add(name)
            print(f"mosaic: prompt override {name}.md is invalid ({exc!r}); using built-in. "
                  f"Keep the {{{', '.join(fmt)}}} placeholder(s) and double literal braces as "
                  "{{ }}.", file=sys.stderr)
        return _PROMPT_DEFAULTS[name].format(**fmt)


def build_week(end_day, week_rows: list[dict], day_narratives: list[dict],
               plans: list[dict], commitments: list[dict],
               avg_focus: int, total_minutes: float, categories: dict[str, float]) -> tuple[str, str]:
    """Assemble the week-review prompt from stored rollups + narratives + the commitment ledger."""
    lines: list[str] = [f"WEEK ENDING {end_day} — daily rollups:"]
    for r in week_rows:
        cats = ", ".join(f"{n} {m:.0f}m" for n, m in
                         sorted(r["category_minutes"].items(), key=lambda kv: -kv[1])[:4])
        start = r["first_activity"][11:16] if r.get("first_activity") else "--:--"
        lines.append(
            f"  {r['date']}: {r['total_minutes']:.0f}m active from {start}, "
            f"focus {r.get('focus_score') if r.get('focus_score') is not None else '?'}, "
            f"{r['session_count']} sessions (longest {r['longest_session_minutes']:.0f}m), "
            f"claude {r['claude_code_minutes']:.0f}m | {cats}"
        )
    if day_narratives:
        lines.append("DAILY HEADLINES:")
        for n in day_narratives:
            lines.append(f"  {n['date']}: {n['headline']}")
    if plans:
        lines.append("STATED PLANS:")
        for p in plans:
            lines.append(f"  {p['date']}: " + "; ".join(p["priorities"]))
    if commitments:
        lines.append("COMMITMENT LEDGER (recommendation → outcome):")
        for c in commitments:
            lines.append(f'  {c["date"]}: "{c["recommendation"]}" → {c["status"]}')
    cat_str = ", ".join(f"{n} {m:.0f}m" for n, m in sorted(categories.items(), key=lambda kv: -kv[1]))
    lines.append(f"WEEK AVERAGE FOCUS: {avg_focus}. WEEK TOTAL: {total_minutes:.0f} min. "
                 f"CATEGORY MIX: {cat_str}")
    return _system_prompt("week_system"), "\n".join(lines)


def _build_yesterday_block(prior: CoachingOutput | None) -> str:
    """One-line-per-metric summary of the prior day's stored narrative, for trend comparison."""
    if prior is None:
        return ""
    n = prior.narrative
    lines = [
        "YESTERDAY:",
        f"  Focus score: {n.focus_score}/100. Active: {n.total_active_minutes:.0f} min.",
    ]
    if n.categories:
        cat_str = ", ".join(f"{c.name} {c.pct:.0f}%" for c in n.categories)
        lines.append(f"  Categories: {cat_str}")
    if n.headline:
        lines.append(f'  Headline: "{n.headline}"')
    return "\n".join(lines)


def _build_trend_block(trend: dict | None) -> str:
    """Compact multi-day trend summary (from the rollup store) for week-level context."""
    if not trend:
        return ""
    s = trend.get("summary", {})
    lines = ["LAST 7 DAYS:"]
    if s.get("avg_start_min") is not None:
        h, m = divmod(int(s["avg_start_min"]), 60)
        lines.append(f"  Avg start time: {h:02d}:{m:02d}. Avg active: {s.get('avg_total_minutes', 0):.0f} min/day "
                     f"over {s.get('active_days', 0)} active days.")
    if s.get("deep_work_streak"):
        lines.append(f"  Deep-work streak: {s['deep_work_streak']} consecutive day(s).")
    cats = s.get("categories", [])[:4]
    if cats:
        lines.append("  Category mix (7d): " + ", ".join(f"{c['name']} {c['minutes']:.0f}m" for c in cats))
    return "\n".join(lines) if len(lines) > 1 else ""


def _build_plan_block(plan: dict | None) -> str:
    if not plan or not plan.get("priorities"):
        return ""
    lines = ["TODAY'S PRIORITIES (stated by the user this morning — judge the day against these):"]
    for i, p in enumerate(plan["priorities"], 1):
        lines.append(f"  {i}. {p}")
    if plan.get("note"):
        lines.append(f"  Note: {plan['note']}")
    return "\n".join(lines)


def _build_commitment_block(commitment: dict | None) -> str:
    if not commitment:
        return ""
    return (
        f"YESTERDAY'S COMMITMENT (issued {commitment['date']} — judge whether it was followed):\n"
        f'  "{commitment["recommendation"]}"'
    )


def _build_backlog_block(backlog: list[dict] | None) -> str:
    if not backlog:
        return ""
    lines = ["AUTOMATION BACKLOG (reuse these exact workflow_name values for recurring workflows):"]
    for b in backlog[:15]:
        lines.append(
            f'  - "{b["workflow_name"]}" (seen {b["days_seen"]} day(s), status: {b["status"]})'
        )
    return "\n".join(lines)


def _build_coaching_context(
    ctx: DayContext,
    prior: CoachingOutput | None = None,
    trend: dict | None = None,
    plan: dict | None = None,
    commitment: dict | None = None,
    backlog: list[dict] | None = None,
    focus: object | None = None,
) -> str:
    """Prepend a pre-computed pattern summary to help the LLM coach rather than just narrate."""
    lines: list[str] = []

    plan_block = _build_plan_block(plan)
    if plan_block:
        lines.append(plan_block)

    commitment_block = _build_commitment_block(commitment)
    if commitment_block:
        lines.append(commitment_block)

    if focus is not None:
        lines.append(
            f"COMPUTED FOCUS SCORE: {focus.explain()} — copy {focus.score} into narrative.focus_score."
        )

    trend_block = _build_trend_block(trend)
    if trend_block:
        lines.append(trend_block)

    yesterday_block = _build_yesterday_block(prior)
    if yesterday_block:
        lines.append(yesterday_block)

    backlog_block = _build_backlog_block(backlog)
    if backlog_block:
        lines.append(backlog_block)

    # Work start / end time
    if ctx.timeline:
        first = dtparser.isoparse(ctx.timeline[0].start).astimezone()
        last = dtparser.isoparse(ctx.timeline[-1].end).astimezone()
        lines.append(f"PATTERN: Work started at {first.strftime('%H:%M')}, last activity at {last.strftime('%H:%M')}.")
        if last.hour >= 22:
            lines.append("PATTERN: Late-night work detected (past 10pm).")

    # Session analysis
    if ctx.sessions:
        session_mins = [s.minutes for s in ctx.sessions]
        longest = max(session_mins)
        short_count = sum(1 for m in session_mins if m < 15)
        lines.append(
            f"PATTERN: {len(ctx.sessions)} work sessions — longest {longest:.0f} min, "
            f"{short_count} sessions under 15 min (fragmentation indicator)."
        )
        # Find deep focus sessions
        deep = [s for s in ctx.sessions if s.minutes >= 45]
        if deep:
            starts = [dtparser.isoparse(s.start).astimezone().strftime('%H:%M') for s in deep]
            lines.append(f"PATTERN: Deep focus sessions (45+ min) starting at: {', '.join(starts)}.")

    # Claude Code sessions
    if ctx.claude_sessions:
        lines.append(f"PATTERN: {len(ctx.claude_sessions)} Claude Code sessions detected:")
        for cs in ctx.claude_sessions[:8]:
            lines.append(
                f"  - [{cs.started_at[11:16]}–{cs.ended_at[11:16]}] {cs.project} "
                f"({cs.minutes:.0f} min, {cs.num_turns} turns)"
            )

    # Context switching — discount switching that happens while agents are running.
    if len(ctx.timeline) > 20:
        if ctx.claude_code_minutes > 0 and ctx.total_active_minutes:
            share = min(1.0, ctx.claude_code_minutes / ctx.total_active_minutes)
            lines.append(
                f"PATTERN: {len(ctx.timeline)} window focus events, but Claude agents were active "
                f"for ~{share:.0%} of the day — much of the switching is agent orchestration, "
                "not distraction. Judge accordingly."
            )
        else:
            lines.append(
                f"PATTERN: {len(ctx.timeline)} window focus events — high context switching. "
                "Consider whether this was necessary or distracted."
            )

    return "\n".join(lines)


# Cap on raw timeline blocks sent to the LLM. The full timeline lives in the
# DayContext for the calendar/feed; the model gets an even downsample so it still
# sees the whole day (start to end) without the prompt ballooning on fragmented days.
_PROMPT_TIMELINE_CAP = 60


def _downsample(blocks: list, cap: int) -> list:
    """Evenly sample ``cap`` items across the list, always keeping first and last."""
    n = len(blocks)
    if n <= cap:
        return blocks
    idx = sorted({round(i * (n - 1) / (cap - 1)) for i in range(cap)})
    return [blocks[i] for i in idx]


def build(
    horizon: str,
    ctx: DayContext,
    prior: CoachingOutput | None = None,
    trend: dict | None = None,
    plan: dict | None = None,
    commitment: dict | None = None,
    backlog: list[dict] | None = None,
    focus: object | None = None,
) -> tuple[str, str]:
    system = _system_prompt("day_system", horizon=horizon)
    coaching_context = _build_coaching_context(
        ctx, prior, trend, plan=plan, commitment=commitment, backlog=backlog, focus=focus
    )
    prompt_ctx = ctx
    if len(ctx.timeline) > _PROMPT_TIMELINE_CAP:
        prompt_ctx = ctx.model_copy(
            update={"timeline": _downsample(ctx.timeline, _PROMPT_TIMELINE_CAP)}
        )
    ctx_json = prompt_ctx.model_dump_json()
    user = f"{coaching_context}\n\n---\n\n{ctx_json}" if coaching_context else ctx_json
    return system, user

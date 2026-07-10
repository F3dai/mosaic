"""Human-readable markdown export of a coaching run."""

from __future__ import annotations

from pathlib import Path

from ..coaching.schemas import CoachingOutput
from ..config import Settings


def render(output: CoachingOutput) -> str:
    n = output.narrative
    lines: list[str] = [f"# {n.date} — {n.headline}", "", n.narrative_markdown, ""]

    if n.highlights:
        lines.append("## Highlights")
        lines += [f"- {h}" for h in n.highlights]
        lines.append("")

    lines.append(f"**Focus score:** {n.focus_score}/100  |  **Active:** {n.total_active_minutes:.0f} min")
    lines.append("")

    if n.commitment_check:
        cc = n.commitment_check
        lines.append(f"## Yesterday's commitment — {cc.verdict.upper()}")
        lines.append(f'> "{cc.recommendation}"')
        if cc.note:
            lines.append(f"\n{cc.note}")
        lines.append("")

    if n.plan_review:
        lines.append("## Plan review")
        for item in n.plan_review:
            lines.append(f"- [{item.verdict}] {item.priority} ({item.minutes:.0f} min) {item.note}".rstrip())
        lines.append("")

    if n.recommendation:
        lines.append("## Tomorrow" if n.horizon == "day" else "## Next week")
        lines.append(f"**{n.recommendation}**")
        lines.append("")

    if n.categories:
        lines.append("## Where the time went")
        lines += [f"- {c.name}: {c.minutes:.0f} min ({c.pct:.0f}%)" for c in n.categories]
        lines.append("")

    if output.projects.projects:
        lines.append("## Projects & tasks")
        for p in output.projects.projects:
            lines.append(f"### {p.project} — {p.minutes:.0f} min (confidence {p.confidence:.0%})")
            for t in p.tasks:
                lines.append(f"- {t.task} ({t.minutes:.0f} min)")
        lines.append("")

    if output.automation.candidates:
        lines.append("## Worth automating")
        for c in output.automation.candidates:
            lines.append(
                f"{c.rank}. **{c.workflow_name}** — saves ~{c.est_reclaimed_minutes_per_day:.0f} min/day "
                f"({c.effort} effort)"
            )
            lines.append(f"   {c.description}")
            if c.suggested_tool:
                lines.append(f"   _Suggested:_ {c.suggested_tool}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def export(settings: Settings, output: CoachingOutput) -> Path:
    settings.exports_dir.mkdir(parents=True, exist_ok=True)
    suffix = "" if output.narrative.horizon == "day" else f"-{output.narrative.horizon}"
    path = settings.exports_dir / f"{output.narrative.date}{suffix}.md"
    path.write_text(render(output))
    return path

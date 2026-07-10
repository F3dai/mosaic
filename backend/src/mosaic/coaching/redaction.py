"""The privacy chokepoint: scrub a DayContext before it is prompted or sent anywhere.

Runs after aggregation and before any prompt build / network call. Drops or masks
apps, window titles, and domains matched by ``~/.config/mosaic/redaction.toml``.
"""

from __future__ import annotations

import re
import sys
import tomllib
from fnmatch import fnmatch
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from .schemas import DayContext

REDACTED = "[redacted]"


class Denylist(BaseModel):
    enabled: bool = True
    default_action: Literal["drop", "mask"] = "drop"
    apps: list[str] = Field(default_factory=list)
    title_regex: list[str] = Field(default_factory=list)
    url_domains: list[str] = Field(default_factory=list)


class RedactionAudit(BaseModel):
    dropped: int = 0
    masked: int = 0


_warned_missing_denylist = False


def load_denylist(path: Path) -> Denylist:
    global _warned_missing_denylist
    if not path.exists():
        if not _warned_missing_denylist:
            _warned_missing_denylist = True
            print(f"mosaic: {path} not found — redaction is DISABLED; app names, "
                  "window titles, and domains go to the LLM unfiltered. Copy "
                  "config/redaction.toml.example there to enable it.", file=sys.stderr)
        return Denylist()
    with path.open("rb") as fh:
        return Denylist(**tomllib.load(fh))


def _app_denied(app: str, dl: Denylist) -> bool:
    app_l = app.lower()
    return any(term.lower() in app_l for term in dl.apps)


def _title_denied(title: str, patterns: list[re.Pattern]) -> bool:
    return any(p.search(title) for p in patterns)


def _domain_denied(domain: str, dl: Denylist) -> bool:
    return any(fnmatch(domain, pat) or pat in domain for pat in dl.url_domains)


def scrub(
    ctx: DayContext, dl: Denylist, *, send_title_samples: bool = False
) -> tuple[DayContext, RedactionAudit]:
    """Return a scrubbed copy of ctx plus an audit of what was removed."""
    if not dl.enabled:
        return ctx, RedactionAudit()
    patterns = [re.compile(p) for p in dl.title_regex]
    audit = RedactionAudit()
    out = ctx.model_copy(deep=True)

    def handle_text(text: str) -> str | None:
        """Returns masked text, None to drop, or the text unchanged."""
        if _title_denied(text, patterns):
            if dl.default_action == "drop":
                audit.dropped += 1
                return None
            audit.masked += 1
            return REDACTED
        return text

    # apps
    kept_apps = []
    for app in out.apps:
        if _app_denied(app.app, dl):
            if dl.default_action == "drop":
                audit.dropped += 1
                continue
            app.app = REDACTED
            audit.masked += 1
        if not send_title_samples:
            app.title_samples = []
        else:
            app.title_samples = [t for t in (handle_text(s) for s in app.title_samples) if t]
        kept_apps.append(app)
    out.apps = kept_apps

    # timeline blocks
    kept_blocks = []
    for block in out.timeline:
        if _app_denied(block.app, dl):
            if dl.default_action == "drop":
                audit.dropped += 1
                continue
            block.app = REDACTED
            block.title = REDACTED
            audit.masked += 1
            kept_blocks.append(block)
            continue
        new_title = handle_text(block.title)
        if new_title is None:
            block.title = REDACTED  # keep the time block, lose the title
        else:
            block.title = new_title
        kept_blocks.append(block)
    out.timeline = kept_blocks

    # domains
    kept_domains = []
    for dom in out.domains:
        if _domain_denied(dom.domain, dl):
            if dl.default_action == "drop":
                audit.dropped += 1
                continue
            dom.domain = REDACTED
            audit.masked += 1
        kept_domains.append(dom)
    out.domains = kept_domains

    return out, audit

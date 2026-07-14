"""Detect and strip likely secrets from prompt text BEFORE it is stored anywhere.

Transcripts occasionally contain pasted API keys. Redaction happens at ingest
time so a secret value never reaches the Mosaic database, any prompt sample, or
an LLM — only the *kind* of secret and the day it was seen are kept, which the
analyzer surfaces as a deterministic hygiene finding.
"""

from __future__ import annotations

import re

# Ordered: specific vendor patterns first so `kinds` names the vendor, then the
# generic assignment catch-all.
SECRET_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("anthropic_api_key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}")),
    ("openrouter_api_key", re.compile(r"sk-or-[A-Za-z0-9_\-]{8,}")),
    ("openai_style_key", re.compile(r"sk-[A-Za-z0-9_\-]{20,}")),
    ("github_token", re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("generic_secret_assignment", re.compile(
        r"""(?ix)\b(api[_-]?key|secret|token|password|passwd)\b["']?\s*[:=]\s*["']?[A-Za-z0-9_\-]{16,}"""
    )),
]


def redact_secrets(text: str) -> tuple[str, list[str]]:
    """Replace secret-shaped substrings with ``[REDACTED:<kind>]``; return kinds found."""
    kinds: list[str] = []
    for kind, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            kinds.append(kind)
            text = pattern.sub(f"[REDACTED:{kind}]", text)
    return text, kinds

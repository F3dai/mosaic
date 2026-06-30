"""Resolve ActivityWatch bucket ids by prefix + hostname.

Always resolve by prefix rather than hardcoding ``aw-watcher-window_<host>`` so this
keeps working if aw-awatcher (or a future watcher) uses a slightly different suffix.
"""

from __future__ import annotations

from .client import AW

WINDOW_PREFIX = "aw-watcher-window"
AFK_PREFIX = "aw-watcher-afk"
WEB_PREFIX = "aw-watcher-web"


def resolve(aw: AW, prefix: str, hostname: str) -> str | None:
    buckets = aw.buckets()
    exact = f"{prefix}_{hostname}"
    if exact in buckets:
        return exact
    for bucket_id in buckets:
        if bucket_id.startswith(prefix):
            return bucket_id
    return None


def window_bucket(aw: AW, hostname: str) -> str | None:
    return resolve(aw, WINDOW_PREFIX, hostname)


def afk_bucket(aw: AW, hostname: str) -> str | None:
    return resolve(aw, AFK_PREFIX, hostname)


def web_bucket(aw: AW, hostname: str) -> str | None:
    # Web bucket id is like aw-watcher-web-chrome (no hostname suffix), so match prefix.
    return resolve(aw, WEB_PREFIX, hostname)

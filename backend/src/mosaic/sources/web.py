"""Browser-tab source — rolls AFK-filtered web events up to domains."""

from __future__ import annotations

from collections import defaultdict
from urllib.parse import urlparse

from ..aw import buckets as bk
from ..aw import queries as q
from ..schemas import DomainStat
from .base import SourceContext


def collect(sctx: SourceContext, *, max_domains: int = 30) -> list[DomainStat]:
    web_b = bk.web_bucket(sctx.aw, sctx.host)
    afk_b = bk.afk_bucket(sctx.aw, sctx.host)
    if not (web_b and afk_b):
        return []

    by_domain: dict[str, float] = defaultdict(float)
    for ev in sctx.aw.query(q.web_active(web_b, afk_b), sctx.start, sctx.end):
        dur = float(ev.get("duration", 0.0))
        data = ev.get("data", {}) or {}
        domain = urlparse(data.get("url", "")).netloc or "unknown"
        by_domain[domain] += dur
    return [
        DomainStat(domain=d, minutes=round(s / 60, 1))
        for d, s in sorted(by_domain.items(), key=lambda kv: -kv[1])[:max_domains]
    ]

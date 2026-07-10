"""Screen-OCR source — samples text captured by the mosaic-screen watcher.

Returns a small, evenly-spread, de-duplicated set of screen-text excerpts so the
coach has a sense of what was actually on screen, not just which app had focus.
"""

from __future__ import annotations

from .base import SourceContext


def collect(sctx: SourceContext, *, max_excerpts: int = 20, max_chars: int = 800) -> list[str]:
    bucket = f"mosaic-screen_{sctx.host}"
    try:
        if bucket not in sctx.aw.buckets():
            return []
        events = sctx.aw.get_events(bucket, start=sctx.start, end=sctx.end, limit=-1)
    except Exception:
        return []

    if not events:
        return []

    step = max(1, len(events) // max_excerpts)
    seen: set[str] = set()
    excerpts: list[str] = []
    for i in range(0, len(events), step):
        text = (events[i].data.get("text") or "").strip()[:max_chars]
        if not text or text in seen:
            continue
        seen.add(text)
        excerpts.append(text)
        if len(excerpts) >= max_excerpts:
            break
    return excerpts

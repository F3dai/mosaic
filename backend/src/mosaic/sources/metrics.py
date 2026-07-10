"""Self-logged metric source — reads mosaic-metric-* AW buckets for the day."""

from __future__ import annotations

from ..schemas import MetricReading
from .base import SourceContext


def collect(sctx: SourceContext) -> list[MetricReading]:
    out: list[MetricReading] = []
    for bucket_id in sctx.aw.buckets():
        if not bucket_id.startswith("mosaic-metric-"):
            continue
        for ev in sctx.aw.get_events(bucket_id, start=sctx.start, end=sctx.end, limit=-1):
            data = ev.data
            out.append(MetricReading(
                metric=data.get("metric", "?"),
                kind=data.get("kind", "?"),
                value=data.get("value"),
                at=ev.timestamp.isoformat(),
                note=data.get("note"),
            ))
    return out

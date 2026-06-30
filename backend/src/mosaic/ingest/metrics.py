"""Define and log custom metrics as ActivityWatch events.

A metric is one bucket ``mosaic-metric-<id>_<hostname>`` (event_type ``mosaic.metric``);
definitions are mirrored in SQLite so the dashboard and coach can enumerate them.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from aw_core.models import Event
from dateutil import parser as dtparser

from ..aw.client import AW
from ..config import Settings
from ..store import repo


def bucket_id(settings: Settings, metric_id: str) -> str:
    return f"mosaic-metric-{metric_id}_{settings.hostname}"


def _coerce(value: Any, kind: str) -> Any:
    if kind == "toggle":
        return str(value).strip().lower() in {"1", "true", "yes", "y", "on", "done"}
    if kind == "scale" or kind == "count":
        try:
            f = float(value)
            return int(f) if f.is_integer() else f
        except (TypeError, ValueError):
            return value
    return value


def define(
    settings: Settings,
    *,
    id: str,
    type: str = "scale",
    prompt: str = "",
    min: float | None = None,
    max: float | None = None,
    aw_url: str | None = None,
) -> str:
    aw = AW(aw_url or settings.aw_url, name="mosaic-cli")
    bid = bucket_id(settings, id)
    aw.create_bucket(bid, "mosaic.metric")
    repo.save_metric_def(settings, id=id, type=type, prompt=prompt, min=min, max=max)
    return bid


def log(
    settings: Settings,
    *,
    id: str,
    value: Any,
    note: str | None = None,
    at: str | None = None,
    aw_url: str | None = None,
) -> dict:
    aw = AW(aw_url or settings.aw_url, name="mosaic-cli")
    defs = {d["id"]: d for d in repo.list_metric_defs(settings)}
    kind = defs.get(id, {}).get("type", "scale")
    coerced = _coerce(value, kind)
    ts = dtparser.isoparse(at).astimezone(timezone.utc) if at else datetime.now(timezone.utc)
    bid = bucket_id(settings, id)
    aw.create_bucket(bid, "mosaic.metric")
    aw.insert_event(
        bid,
        Event(timestamp=ts, duration=timedelta(0),
              data={"metric": id, "kind": kind, "value": coerced, "note": note}),
    )
    return {"metric": id, "kind": kind, "value": coerced, "at": ts.isoformat()}


def list_defs(settings: Settings) -> list[dict]:
    return repo.list_metric_defs(settings)

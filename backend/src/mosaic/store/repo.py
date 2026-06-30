"""CRUD over the Mosaic SQLite store."""

from __future__ import annotations

from datetime import date as Date
from datetime import datetime, timezone

from ..coaching.schemas import CoachingOutput, DailyNarrative
from ..config import Settings
from .db import connect, init_db


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_run(
    settings: Settings,
    *,
    output: CoachingOutput,
    ctx_json: str,
    audit_json: str,
    provider: str,
    model: str,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cost_usd: float | None = None,
) -> int:
    init_db(settings.db_path)
    date = str(output.narrative.date)
    horizon = output.narrative.horizon
    conn = connect(settings.db_path)
    try:
        conn.execute(
            """
            INSERT INTO runs (date, horizon, provider, model, created_at, day_context_json,
                              redaction_audit_json, output_json, edited, input_tokens,
                              output_tokens, cost_usd)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            ON CONFLICT(date, horizon) DO UPDATE SET
                provider=excluded.provider, model=excluded.model, created_at=excluded.created_at,
                day_context_json=excluded.day_context_json,
                redaction_audit_json=excluded.redaction_audit_json,
                output_json=excluded.output_json, input_tokens=excluded.input_tokens,
                output_tokens=excluded.output_tokens, cost_usd=excluded.cost_usd, edited=0
            """,
            (date, horizon, provider, model, _now(), ctx_json, audit_json,
             output.model_dump_json(), input_tokens, output_tokens, cost_usd),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM runs WHERE date=? AND horizon=?", (date, horizon)
        ).fetchone()
        return int(row["id"])
    finally:
        conn.close()


def log_llm_call(
    settings: Settings,
    *,
    run_id: int | None,
    provider: str,
    model: str,
    prompt: str,
    response: str,
    input_tokens: int | None,
    output_tokens: int | None,
    latency_ms: int | None,
) -> None:
    init_db(settings.db_path)
    conn = connect(settings.db_path)
    try:
        conn.execute(
            """INSERT INTO llm_calls (run_id, provider, model, prompt, response,
               input_tokens, output_tokens, latency_ms, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (run_id, provider, model, prompt, response, input_tokens, output_tokens,
             latency_ms, _now()),
        )
        conn.commit()
    finally:
        conn.close()


def get_run(settings: Settings, date: Date | str, horizon: str = "day") -> dict | None:
    init_db(settings.db_path)
    conn = connect(settings.db_path)
    try:
        row = conn.execute(
            "SELECT * FROM runs WHERE date=? AND horizon=?", (str(date), horizon)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_output(settings: Settings, date: Date | str, horizon: str = "day") -> CoachingOutput | None:
    row = get_run(settings, date, horizon)
    if not row or not row.get("output_json"):
        return None
    return CoachingOutput.model_validate_json(row["output_json"])


def update_narrative(
    settings: Settings, date: Date | str, narrative: DailyNarrative, horizon: str = "day"
) -> CoachingOutput | None:
    output = get_output(settings, date, horizon)
    if output is None:
        return None
    narrative.edited_by_user = True
    output.narrative = narrative
    conn = connect(settings.db_path)
    try:
        conn.execute(
            "UPDATE runs SET output_json=?, edited=1 WHERE date=? AND horizon=?",
            (output.model_dump_json(), str(date), horizon),
        )
        conn.commit()
    finally:
        conn.close()
    return output


def list_runs(settings: Settings, limit: int = 60) -> list[dict]:
    init_db(settings.db_path)
    conn = connect(settings.db_path)
    try:
        rows = conn.execute(
            "SELECT date, horizon, provider, model, edited, created_at FROM runs "
            "ORDER BY date DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ----------------------------------------------------------------- metric defs ---
def save_metric_def(
    settings: Settings, *, id: str, type: str, prompt: str, min: float | None, max: float | None
) -> None:
    init_db(settings.db_path)
    conn = connect(settings.db_path)
    try:
        conn.execute(
            """INSERT INTO metric_defs (id, type, prompt, min, max, created_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET type=excluded.type, prompt=excluded.prompt,
                   min=excluded.min, max=excluded.max""",
            (id, type, prompt, min, max, _now()),
        )
        conn.commit()
    finally:
        conn.close()


def list_metric_defs(settings: Settings) -> list[dict]:
    init_db(settings.db_path)
    conn = connect(settings.db_path)
    try:
        rows = conn.execute("SELECT * FROM metric_defs ORDER BY id").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()

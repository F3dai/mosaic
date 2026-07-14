"""CRUD over the Mosaic SQLite store."""

from __future__ import annotations

import json
import re
from datetime import date as Date

from ..coaching.schemas import AutomationCandidate, CoachingOutput, DailyNarrative
from ..config import Settings
from ..util import utc_now_iso as _now
from .db import open_db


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
    date = str(output.narrative.date)
    horizon = output.narrative.horizon
    with open_db(settings.db_path) as conn:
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
    with open_db(settings.db_path) as conn:
        conn.execute(
            """INSERT INTO llm_calls (run_id, provider, model, prompt, response,
               input_tokens, output_tokens, latency_ms, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (run_id, provider, model, prompt, response, input_tokens, output_tokens,
             latency_ms, _now()),
        )
        conn.commit()


def get_run(settings: Settings, date: Date | str, horizon: str = "day") -> dict | None:
    with open_db(settings.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM runs WHERE date=? AND horizon=?", (str(date), horizon)
        ).fetchone()
        return dict(row) if row else None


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
    with open_db(settings.db_path) as conn:
        conn.execute(
            "UPDATE runs SET output_json=?, edited=1 WHERE date=? AND horizon=?",
            (output.model_dump_json(), str(date), horizon),
        )
        conn.commit()
    return output


def list_runs(settings: Settings, limit: int = 60) -> list[dict]:
    with open_db(settings.db_path) as conn:
        rows = conn.execute(
            "SELECT date, horizon, provider, model, edited, created_at FROM runs "
            "ORDER BY date DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------- reflect runs ---
# Reflect reuses the runs table with horizon='reflect' (UNIQUE(date, horizon)),
# but its output/context are reflect schemas, so it gets its own helpers instead
# of overloading the CoachingOutput-typed ones above.


def save_reflect_run(
    settings: Settings, *, date: Date | str, output, ctx_json: str, provider: str, model: str
) -> int:
    with open_db(settings.db_path) as conn:
        conn.execute(
            """
            INSERT INTO runs (date, horizon, provider, model, created_at, day_context_json,
                              redaction_audit_json, output_json, edited)
            VALUES (?, 'reflect', ?, ?, ?, ?, '{}', ?, 0)
            ON CONFLICT(date, horizon) DO UPDATE SET
                provider=excluded.provider, model=excluded.model, created_at=excluded.created_at,
                day_context_json=excluded.day_context_json, output_json=excluded.output_json
            """,
            (str(date), provider, model, _now(), ctx_json, output.model_dump_json()),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM runs WHERE date=? AND horizon='reflect'", (str(date),)
        ).fetchone()
        return int(row["id"])


def get_reflect_run(settings: Settings, date: Date | str | None = None) -> dict | None:
    """The reflect run for ``date``, or the most recent one when date is None."""
    with open_db(settings.db_path) as conn:
        if date is None:
            row = conn.execute(
                "SELECT * FROM runs WHERE horizon='reflect' ORDER BY date DESC LIMIT 1"
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM runs WHERE date=? AND horizon='reflect'", (str(date),)
            ).fetchone()
        return dict(row) if row else None


def list_reflect_runs(settings: Settings, limit: int = 14) -> list[dict]:
    with open_db(settings.db_path) as conn:
        rows = conn.execute(
            "SELECT date, provider, model, created_at, output_json FROM runs "
            "WHERE horizon='reflect' ORDER BY date DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for r in rows:
        headline = ""
        try:
            headline = json.loads(r["output_json"] or "{}").get("headline", "")
        except Exception:  # noqa: BLE001
            pass
        out.append({"date": r["date"], "provider": r["provider"], "model": r["model"],
                    "created_at": r["created_at"], "headline": headline})
    return out


# ----------------------------------------------------------------- metric defs ---
def save_metric_def(
    settings: Settings, *, id: str, type: str, prompt: str, min: float | None, max: float | None
) -> None:
    with open_db(settings.db_path) as conn:
        conn.execute(
            """INSERT INTO metric_defs (id, type, prompt, min, max, created_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET type=excluded.type, prompt=excluded.prompt,
                   min=excluded.min, max=excluded.max""",
            (id, type, prompt, min, max, _now()),
        )
        conn.commit()


# -------------------------------------------------------------------- day plans ---
def set_plan(settings: Settings, day: Date | str, priorities: list[str], note: str | None = None) -> dict:
    with open_db(settings.db_path) as conn:
        conn.execute(
            """INSERT INTO day_plans (date, priorities, note, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(date) DO UPDATE SET
                 priorities=excluded.priorities, note=excluded.note, updated_at=excluded.updated_at""",
            (str(day), json.dumps(priorities), note, _now(), _now()),
        )
        conn.commit()
    return {"date": str(day), "priorities": priorities, "note": note}


def get_plan(settings: Settings, day: Date | str) -> dict | None:
    with open_db(settings.db_path) as conn:
        row = conn.execute("SELECT * FROM day_plans WHERE date=?", (str(day),)).fetchone()
    if row is None:
        return None
    return {"date": row["date"], "priorities": json.loads(row["priorities"]), "note": row["note"]}


# ------------------------------------------------------------------ commitments ---
def save_commitment(settings: Settings, day: Date | str, recommendation: str) -> None:
    """Record the run's ONE recommendation; re-running a day replaces it (and resets status)."""
    with open_db(settings.db_path) as conn:
        conn.execute(
            """INSERT INTO commitments (date, recommendation, status)
               VALUES (?, ?, 'pending')
               ON CONFLICT(date) DO UPDATE SET
                 recommendation=excluded.recommendation, status='pending',
                 evaluation_note=NULL, evaluated_on=NULL""",
            (str(day), recommendation),
        )
        conn.commit()


def get_latest_pending_commitment(settings: Settings, before: Date | str) -> dict | None:
    """The most recent unevaluated recommendation issued before ``before``."""
    with open_db(settings.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM commitments WHERE date < ? AND status='pending' ORDER BY date DESC LIMIT 1",
            (str(before),),
        ).fetchone()
        return dict(row) if row else None


def evaluate_commitment(
    settings: Settings, day: Date | str, *, verdict: str, note: str, evaluated_on: Date | str
) -> None:
    with open_db(settings.db_path) as conn:
        conn.execute(
            "UPDATE commitments SET status=?, evaluation_note=?, evaluated_on=? WHERE date=?",
            (verdict, note, str(evaluated_on), str(day)),
        )
        conn.commit()


def list_commitments(settings: Settings, limit: int = 14) -> list[dict]:
    with open_db(settings.db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM commitments ORDER BY date DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


# ----------------------------------------------------------- automation candidates ---
def _workflow_key(name: str) -> str:
    """Normalize a workflow name into a stable matching key across days."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def upsert_automation_candidates(
    settings: Settings, day: Date | str, candidates: list[AutomationCandidate]
) -> None:
    """Record today's candidates, incrementing days_seen for ones that recur by name."""
    day_str = str(day)
    with open_db(settings.db_path) as conn:
        for c in candidates:
            key = _workflow_key(c.workflow_name)
            row = conn.execute(
                "SELECT first_seen, last_seen, days_seen FROM automation_candidates WHERE workflow_key=?",
                (key,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """INSERT INTO automation_candidates
                       (workflow_key, workflow_name, first_seen, last_seen, days_seen, latest_json)
                       VALUES (?, ?, ?, ?, 1, ?)""",
                    (key, c.workflow_name, day_str, day_str, c.model_dump_json()),
                )
            elif row["last_seen"] != day_str:
                conn.execute(
                    """UPDATE automation_candidates
                       SET last_seen=?, days_seen=days_seen+1, latest_json=?, workflow_name=?
                       WHERE workflow_key=?""",
                    (day_str, c.model_dump_json(), c.workflow_name, key),
                )
            else:
                conn.execute(
                    "UPDATE automation_candidates SET latest_json=? WHERE workflow_key=?",
                    (c.model_dump_json(), key),
                )
        conn.commit()


def list_automation_backlog(settings: Settings, include_dismissed: bool = False) -> list[dict]:
    """The full persistent backlog with lifecycle status, most-recurring first."""
    with open_db(settings.db_path) as conn:
        where = "" if include_dismissed else "WHERE status != 'dismissed'"
        rows = conn.execute(
            f"""SELECT workflow_key, workflow_name, first_seen, last_seen, days_seen,
                       status, built_path, latest_json
                FROM automation_candidates {where}
                ORDER BY days_seen DESC, last_seen DESC"""
        ).fetchall()
        out = []
        for r in rows:
            candidate = AutomationCandidate.model_validate_json(r["latest_json"])
            out.append({
                "workflow_key": r["workflow_key"],
                "workflow_name": r["workflow_name"],
                "first_seen": r["first_seen"],
                "last_seen": r["last_seen"],
                "days_seen": r["days_seen"],
                "status": r["status"],
                "built_path": r["built_path"],
                "candidate": candidate.model_dump(mode="json"),
            })
        return out


def get_automation_candidate(settings: Settings, workflow_key: str) -> dict | None:
    with open_db(settings.db_path) as conn:
        row = conn.execute(
            "SELECT * FROM automation_candidates WHERE workflow_key=?", (workflow_key,)
        ).fetchone()
        return dict(row) if row else None


def set_automation_status(
    settings: Settings, workflow_key: str, status: str, built_path: str | None = None
) -> bool:
    with open_db(settings.db_path) as conn:
        cur = conn.execute(
            "UPDATE automation_candidates SET status=?, built_path=COALESCE(?, built_path) "
            "WHERE workflow_key=?",
            (status, built_path, workflow_key),
        )
        conn.commit()
        return cur.rowcount > 0


def get_recurring_automation_candidates(settings: Settings, min_days_seen: int = 2) -> list[dict]:
    """Candidates that have recurred across at least min_days_seen distinct days, most-recurring first."""
    with open_db(settings.db_path) as conn:
        rows = conn.execute(
            """SELECT workflow_name, first_seen, last_seen, days_seen, latest_json
               FROM automation_candidates WHERE days_seen >= ?
               ORDER BY days_seen DESC, last_seen DESC""",
            (min_days_seen,),
        ).fetchall()
        out = []
        for r in rows:
            candidate = AutomationCandidate.model_validate_json(r["latest_json"])
            out.append({
                "candidate": candidate.model_dump(mode="json"),
                "days_seen": r["days_seen"],
                "first_seen": r["first_seen"],
                "last_seen": r["last_seen"],
            })
        return out


def list_metric_defs(settings: Settings) -> list[dict]:
    with open_db(settings.db_path) as conn:
        rows = conn.execute("SELECT * FROM metric_defs ORDER BY id").fetchall()
        return [dict(r) for r in rows]

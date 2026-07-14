"""Incremental ingestion of Claude Code transcripts into per-day metric rows.

Transcript JSONL files are append-only, so each file is read from a persisted
byte offset (``reflect_files``) — a nightly pass parses only what was appended
since the last run, not the whole corpus. All parsing is defensive: the format
is undocumented and unversioned, so a malformed line is skipped, never fatal.

Privacy invariant: prompt text is secret-redacted (``secrets.redact_secrets``)
*before* it is written to ``reflect_prompts``. Raw secret values never reach
the database.
"""

from __future__ import annotations

import json
import logging
import time as _time
from collections import Counter
from dataclasses import dataclass, field
from datetime import date as Date
from pathlib import Path

from dateutil import parser as dtparser

from ..config import Settings
from ..sources.claude_code import claude_projects_dir, project_name_from_path
from ..store.db import open_db
from ..util import utc_now_iso as _now
from .secrets import redact_secrets

log = logging.getLogger(__name__)

_LOOKBACK_DAYS = 30          # ignore files not touched within this window
_SAMPLE_CHARS = 500          # prompt excerpt truncation
_SAMPLES_PER_FILE_DAY = 40   # cap on stored excerpts per (file, day)
_SHORT_PROMPT_CHARS = 50

_EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
_BASH_WRAPPERS = {"cd", "timeout", "sudo", "env"}


@dataclass
class _DayAcc:
    """Accumulator for one (file, day) chunk of newly-parsed lines."""

    started_at: str | None = None
    ended_at: str | None = None
    prompts: int = 0
    assistant_msgs: int = 0
    tool_calls: int = 0
    interrupts: int = 0
    tool_errors: int = 0
    compactions: int = 0
    continuations: int = 0
    duplicate_prompts: int = 0
    short_prompts: int = 0
    reads: int = 0
    edits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    models: Counter = field(default_factory=Counter)
    tools: Counter = field(default_factory=Counter)
    bash: Counter = field(default_factory=Counter)
    files: Counter = field(default_factory=Counter)
    slash: Counter = field(default_factory=Counter)
    hours: Counter = field(default_factory=Counter)
    secret_kinds: set = field(default_factory=set)
    samples: list[tuple[str, str]] = field(default_factory=list)  # (ts, text)


def ingest(settings: Settings) -> dict:
    """Parse newly-appended transcript lines into the reflect tables.

    Returns ``{"files": <files with new data>, "lines": <lines parsed>}``.
    """
    claude_dir = claude_projects_dir()
    stats = {"files": 0, "lines": 0}
    if not claude_dir.exists():
        return stats

    cutoff = _time.time() - _LOOKBACK_DAYS * 86400
    with open_db(settings.db_path) as conn:
        for path in claude_dir.rglob("*.jsonl"):
            if "subagents" in path.parts or "workflows" in path.parts:
                continue
            try:
                st = path.stat()
            except OSError:
                continue
            if st.st_mtime < cutoff:
                continue

            row = conn.execute(
                "SELECT byte_offset, mtime, size FROM reflect_files WHERE path=?",
                (str(path),),
            ).fetchone()
            offset = int(row["byte_offset"]) if row else 0
            if row and st.st_size == row["size"] and st.st_mtime == row["mtime"]:
                continue  # unchanged
            if st.st_size < offset:
                # File shrank (rotation/rewrite): drop derived rows and restart.
                conn.execute("DELETE FROM reflect_sessions WHERE file=?", (str(path),))
                conn.execute("DELETE FROM reflect_prompts WHERE file=?", (str(path),))
                offset = 0

            parsed, new_offset = _parse_file(conn, path, offset)
            if parsed is None:
                continue
            per_day, lines = parsed
            project = project_name_from_path(path, claude_dir)
            for day, acc in per_day.items():
                _merge_day(conn, str(path), project, day, acc)
            conn.execute(
                """INSERT INTO reflect_files (path, byte_offset, mtime, size, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(path) DO UPDATE SET byte_offset=excluded.byte_offset,
                       mtime=excluded.mtime, size=excluded.size, updated_at=excluded.updated_at""",
                (str(path), new_offset, st.st_mtime, st.st_size, _now()),
            )
            conn.commit()  # per file: offset and derived rows land atomically
            if lines:
                stats["files"] += 1
                stats["lines"] += lines
    return stats


def _parse_file(conn, path: Path, offset: int):
    """Parse complete lines from ``offset``; return ((per_day, n_lines), new_offset).

    Only advances past the last newline — a partially-written trailing line is
    left for the next pass instead of being skipped forever.
    """
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            raw = f.read()
    except OSError:
        return None, offset
    if not raw:
        return ({}, 0), offset
    last_nl = raw.rfind(b"\n")
    if last_nl == -1:
        return ({}, 0), offset  # no complete new line yet
    chunk, new_offset = raw[: last_nl + 1], offset + last_nl + 1

    per_day: dict[str, _DayAcc] = {}
    last_day: str | None = None
    last_prompt_norm: str | None = None
    n = 0
    for line_bytes in chunk.split(b"\n"):
        if not line_bytes.strip():
            continue
        n += 1
        try:
            obj = json.loads(line_bytes)
        except Exception:  # noqa: BLE001 — malformed line, skip
            continue
        if not isinstance(obj, dict):
            continue
        try:
            last_day = _consume_line(conn, obj, per_day, last_day) or last_day
            # duplicate-prompt detection needs cross-line state
            last_prompt_norm = _track_duplicates(obj, per_day, last_day, last_prompt_norm)
        except Exception:  # noqa: BLE001 — never let one line kill the pass
            continue
    return (per_day, n), new_offset


def _acc_for(per_day: dict[str, _DayAcc], day: str | None) -> _DayAcc | None:
    if day is None:
        return None
    if day not in per_day:
        per_day[day] = _DayAcc()
    return per_day[day]


def _user_text(msg: dict) -> tuple[str, bool, int]:
    """(joined text, has_tool_result, n_error_results) for a user message."""
    content = msg.get("content")
    if isinstance(content, str):
        return content, False, 0
    texts: list[str] = []
    has_tr, errors = False, 0
    if isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text":
                texts.append(str(block.get("text") or ""))
            elif btype == "tool_result":
                has_tr = True
                if block.get("is_error"):
                    errors += 1
    return "\n".join(texts), has_tr, errors


def _bash_head(command: str) -> str:
    """First meaningful token of a Bash command (unwraps cd/timeout/sudo/env chains)."""
    for segment in command.replace("\n", ";").replace("&&", ";").split(";"):
        tokens = segment.strip().split()
        if not tokens:
            continue
        head = tokens[0]
        if head in _BASH_WRAPPERS:
            continue
        return head[:40]
    return "?"


def _consume_line(conn, obj: dict, per_day: dict[str, _DayAcc], last_day: str | None) -> str | None:
    """Fold one transcript line into the accumulators; return the line's local day."""
    ts_str = obj.get("timestamp")
    dt = None
    if ts_str:
        try:
            dt = dtparser.isoparse(ts_str).astimezone()
        except Exception:  # noqa: BLE001
            dt = None
    day = dt.date().isoformat() if dt else last_day

    ltype = obj.get("type")
    if ltype == "summary" or obj.get("isCompactSummary"):
        acc = _acc_for(per_day, day)
        if acc:
            acc.compactions += 1
        return day

    acc = _acc_for(per_day, day)
    if acc is None:
        return day
    if dt:
        iso = dt.isoformat()
        if acc.started_at is None or iso < acc.started_at:
            acc.started_at = iso
        if acc.ended_at is None or iso > acc.ended_at:
            acc.ended_at = iso

    msg = obj.get("message") or {}
    if ltype == "user":
        text, has_tool_result, errors = _user_text(msg)
        acc.tool_errors += errors
        if has_tool_result or obj.get("isMeta"):
            return day
        if not text:
            return day
        if "[Request interrupted" in text:
            acc.interrupts += 1
        elif "<command-name>" in text:
            name = text.split("<command-name>", 1)[1].split("<", 1)[0].strip()
            if name:
                acc.slash[name[:40]] += 1
        elif text.startswith("This session is being continued"):
            acc.continuations += 1
        elif not text.startswith("<"):
            acc.prompts += 1
            if dt:
                acc.hours[dt.hour] += 1
            if len(text) < _SHORT_PROMPT_CHARS:
                acc.short_prompts += 1
            clean, kinds = redact_secrets(text)
            acc.secret_kinds.update(kinds)
            if len(acc.samples) < _SAMPLES_PER_FILE_DAY:
                acc.samples.append((ts_str or "", clean[:_SAMPLE_CHARS]))
    elif ltype == "assistant":
        acc.assistant_msgs += 1
        model = msg.get("model")
        if model and model != "<synthetic>":
            acc.models[str(model)[:60]] += 1
        _count_usage(conn, obj, msg, acc, day)
        for block in msg.get("content") or []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = str(block.get("name") or "?")[:40]
            acc.tool_calls += 1
            acc.tools[name] += 1
            tool_input = block.get("input") or {}
            if not isinstance(tool_input, dict):
                continue
            if name == "Bash":
                acc.bash[_bash_head(str(tool_input.get("command") or ""))] += 1
            elif name == "Read":
                acc.reads += 1
            elif name in _EDIT_TOOLS:
                acc.edits += 1
                fp = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
                if fp:
                    home = str(Path.home())
                    if fp.startswith(home):
                        fp = "~" + fp[len(home):]
                    acc.files[fp[:200]] += 1
    return day


def _count_usage(conn, obj: dict, msg: dict, acc: _DayAcc, day: str | None) -> None:
    """Add usage tokens once per (message.id, requestId) — the same API response
    appears on multiple transcript lines and would double-count otherwise."""
    usage = msg.get("usage")
    if not isinstance(usage, dict):
        return
    mid = msg.get("id")
    if mid:
        key = f"{mid}|{obj.get('requestId') or ''}"
        cur = conn.execute(
            "INSERT OR IGNORE INTO reflect_seen_usage (key, day) VALUES (?, ?)", (key, day)
        )
        if cur.rowcount == 0:
            return  # already counted
    acc.input_tokens += int(usage.get("input_tokens") or 0)
    acc.output_tokens += int(usage.get("output_tokens") or 0)
    acc.cache_read_tokens += int(usage.get("cache_read_input_tokens") or 0)
    acc.cache_write_tokens += int(usage.get("cache_creation_input_tokens") or 0)


def _track_duplicates(
    obj: dict, per_day: dict[str, _DayAcc], day: str | None, last_norm: str | None
) -> str | None:
    """Count consecutive user prompts with identical normalized text."""
    if obj.get("type") != "user" or obj.get("isMeta"):
        return last_norm
    text, has_tool_result, _ = _user_text(obj.get("message") or {})
    if has_tool_result or not text or text.startswith(("<", "[Request interrupted", "This session is being continued")):
        return last_norm
    norm = " ".join(text.lower().split())
    acc = _acc_for(per_day, day)
    if acc and last_norm is not None and norm == last_norm:
        acc.duplicate_prompts += 1
    return norm


def _merge_json(existing: str | None, new: Counter) -> str:
    try:
        merged = Counter({str(k): int(v) for k, v in json.loads(existing or "{}").items()})
    except Exception:  # noqa: BLE001
        merged = Counter()
    merged.update({str(k): int(v) for k, v in new.items()})
    return json.dumps(dict(merged))


def _merge_day(conn, file: str, project: str, day: str, acc: _DayAcc) -> None:
    row = conn.execute(
        "SELECT * FROM reflect_sessions WHERE file=? AND day=?", (file, day)
    ).fetchone()
    prev = dict(row) if row else {}

    def add(col: str, val: int) -> int:
        return int(prev.get(col) or 0) + val

    started = min(filter(None, [prev.get("started_at"), acc.started_at]), default=None)
    ended = max(filter(None, [prev.get("ended_at"), acc.ended_at]), default=None)
    try:
        kinds = set(json.loads(prev.get("secret_kinds_json") or "[]"))
    except Exception:  # noqa: BLE001
        kinds = set()
    kinds |= acc.secret_kinds

    conn.execute(
        """INSERT OR REPLACE INTO reflect_sessions
           (file, day, project, started_at, ended_at, prompts, assistant_msgs, tool_calls,
            interrupts, tool_errors, compactions, continuations, duplicate_prompts,
            short_prompts, reads, edits, input_tokens, output_tokens, cache_read_tokens,
            cache_write_tokens, model_json, tool_json, bash_json, files_json, slash_json,
            hour_json, secret_kinds_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            file, day, project, started, ended,
            add("prompts", acc.prompts), add("assistant_msgs", acc.assistant_msgs),
            add("tool_calls", acc.tool_calls), add("interrupts", acc.interrupts),
            add("tool_errors", acc.tool_errors), add("compactions", acc.compactions),
            add("continuations", acc.continuations),
            add("duplicate_prompts", acc.duplicate_prompts),
            add("short_prompts", acc.short_prompts), add("reads", acc.reads),
            add("edits", acc.edits), add("input_tokens", acc.input_tokens),
            add("output_tokens", acc.output_tokens),
            add("cache_read_tokens", acc.cache_read_tokens),
            add("cache_write_tokens", acc.cache_write_tokens),
            _merge_json(prev.get("model_json"), acc.models),
            _merge_json(prev.get("tool_json"), acc.tools),
            _merge_json(prev.get("bash_json"), acc.bash),
            _merge_json(prev.get("files_json"), acc.files),
            _merge_json(prev.get("slash_json"), acc.slash),
            _merge_json(prev.get("hour_json"), acc.hours),
            json.dumps(sorted(kinds)),
        ),
    )
    if acc.samples:
        have = conn.execute(
            "SELECT COUNT(*) AS c FROM reflect_prompts WHERE file=? AND day=?", (file, day)
        ).fetchone()["c"]
        room = max(0, _SAMPLES_PER_FILE_DAY - int(have))
        for ts, text in acc.samples[:room]:
            conn.execute(
                "INSERT INTO reflect_prompts (file, day, ts, project, text) VALUES (?, ?, ?, ?, ?)",
                (file, day, ts, project, text),
            )

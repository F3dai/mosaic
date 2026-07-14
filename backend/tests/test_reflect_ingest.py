"""Reflect ingestion: transcript parsing, dedup, secrets, incrementality."""

import json
from datetime import date as Date

import pytest
from dateutil import parser as dtparser

from mosaic.reflect import analyzer, ingest as ingest_mod
from mosaic.store.db import open_db

DAY = "2026-07-10"
TS = f"{DAY}T12:{{m:02d}}:00+00:00"


def _line(minute: int, **kw) -> str:
    return json.dumps({"timestamp": TS.format(m=minute), **kw})


def _user(minute: int, text: str, **kw) -> str:
    return _line(minute, type="user", message={"role": "user", "content": text}, **kw)


def _assistant(minute: int, *, mid="m1", req="r1", tokens=10, content=None) -> str:
    return _line(
        minute,
        type="assistant",
        requestId=req,
        message={
            "role": "assistant",
            "id": mid,
            "model": "claude-sonnet-5",
            "usage": {"input_tokens": tokens, "output_tokens": tokens * 2,
                      "cache_read_input_tokens": 5, "cache_creation_input_tokens": 3},
            "content": content or [{"type": "text", "text": "ok"}],
        },
    )


@pytest.fixture
def claude_dir(tmp_path, monkeypatch):
    d = tmp_path / "claude-projects"
    (d / "-home-test-Projects-demo").mkdir(parents=True)
    monkeypatch.setattr(ingest_mod, "claude_projects_dir", lambda: d)
    return d


def _write(claude_dir, name, lines):
    path = claude_dir / "-home-test-Projects-demo" / name
    path.write_text("\n".join(lines) + "\n")
    return path


def test_ingest_counts_everything(settings, claude_dir):
    tool_use = [
        {"type": "tool_use", "name": "Bash", "input": {"command": "cd /x && git status"}},
        {"type": "tool_use", "name": "Edit", "input": {"file_path": "/home/test/Projects/demo/a.py"}},
        {"type": "tool_use", "name": "Read", "input": {"file_path": "/home/test/Projects/demo/a.py"}},
    ]
    lines = [
        _user(0, "Fix the login bug in auth.py please"),
        _assistant(1, mid="m1", req="r1", content=tool_use),
        _assistant(1, mid="m1", req="r1"),  # duplicate usage record — counted once
        _line(2, type="user", message={"role": "user", "content": [
            {"type": "tool_result", "is_error": True, "content": "boom"}]}),
        _user(3, "short"),                                    # short prompt
        _user(4, "short"),                                    # consecutive duplicate
        _user(5, "[Request interrupted by user]"),
        _user(6, "<command-name>/model</command-name>"),
        _user(7, "This session is being continued from a previous conversation..."),
        _line(8, type="user", isMeta=True, message={"role": "user", "content": "meta"}),
        _line(9, type="user", isCompactSummary=True, message={"role": "user", "content": "summary"}),
        _user(10, "my key is sk-ant-abcdefghijklmnop keep it safe"),  # gitleaks:allow — fake, tests redaction
        "not json at all {{{",                                 # malformed — skipped
        json.dumps({"type": "user", "message": {"content": "no timestamp -> last day"}}),
    ]
    _write(claude_dir, "session-a.jsonl", lines)
    # subagent transcripts are excluded
    (claude_dir / "-home-test-Projects-demo" / "subagents").mkdir()
    _write(claude_dir, "subagents/agent-x.jsonl", [_user(0, "hidden prompt")])

    stats = ingest_mod.ingest(settings)
    assert stats["files"] == 1

    ctx = analyzer.build_context(Date(2026, 7, 10), settings)
    assert ctx.sessions == 1
    # fix-bug, short, short, secret line, plus the timestamp-less line (attributed
    # to the file's last seen day)
    assert ctx.prompts == 5
    assert ctx.assistant_msgs == 2
    assert ctx.tool_calls == 3
    assert ctx.tool_errors == 1
    assert ctx.interrupts == 1
    assert ctx.continuations == 1
    assert ctx.compactions == 1
    assert ctx.duplicate_prompts == 1
    assert ctx.slash_command_counts == {"/model": 1}
    assert ctx.model_mix == {"claude-sonnet-5": 2}
    assert ctx.tool_histogram == {"Bash": 1, "Edit": 1, "Read": 1}
    assert ctx.bash_command_types == {"git": 1}
    # (home-prefix shortening applies only to the real $HOME, not this fake path)
    assert ctx.top_edited_files == [("/home/test/Projects/demo/a.py", 1)]
    # usage deduped on (message.id, requestId): one record only
    assert ctx.input_tokens == 10 and ctx.output_tokens == 20
    # secret detected, value never stored
    assert [d.kind for d in ctx.secret_detections] == ["anthropic_api_key"]
    assert any("[REDACTED:anthropic_api_key]" in s.text for s in ctx.prompt_samples)
    with open_db(settings.db_path) as conn:
        blob = " ".join(r["text"] for r in conn.execute("SELECT text FROM reflect_prompts"))
    assert "sk-ant-" not in blob
    assert "hidden prompt" not in blob


def test_ingest_is_incremental(settings, claude_dir):
    path = _write(claude_dir, "session-b.jsonl", [_user(0, "first prompt of the day here")])
    ingest_mod.ingest(settings)
    stats = ingest_mod.ingest(settings)
    assert stats == {"files": 0, "lines": 0}  # unchanged file skipped entirely

    # Append: only the tail is parsed; counters accumulate.
    with open(path, "a") as f:
        f.write(_user(30, "a second prompt, appended later") + "\n")
        f.write("{\"partial\": ")  # torn trailing line — must NOT be consumed
    stats = ingest_mod.ingest(settings)
    assert stats == {"files": 1, "lines": 1}

    ctx = analyzer.build_context(Date(2026, 7, 10), settings)
    assert ctx.prompts == 2
    assert ctx.minutes == 30.0

    # Completing the torn line later ingests it.
    with open(path, "a") as f:
        f.write("1}\n")
        f.write(_user(45, "third prompt") + "\n")
    ingest_mod.ingest(settings)
    ctx = analyzer.build_context(Date(2026, 7, 10), settings)
    assert ctx.prompts == 3


def test_baselines_from_trailing_week(settings, claude_dir):
    old = [
        json.dumps({"timestamp": "2026-07-08T10:00:00+00:00", "type": "user",
                    "message": {"content": "an older prompt from two days ago"}}),
        json.dumps({"timestamp": "2026-07-08T11:00:00+00:00", "type": "user",
                    "message": {"content": "another older prompt that day"}}),
    ]
    _write(claude_dir, "session-old.jsonl", old)
    _write(claude_dir, "session-new.jsonl", [_user(0, "today's single prompt")])
    ingest_mod.ingest(settings)
    ctx = analyzer.build_context(Date(2026, 7, 10), settings)
    b = {x.metric: x for x in ctx.baselines}
    assert b["prompts"].today == 1.0
    assert b["prompts"].avg_7d == 2.0


def _at(iso_day: str, minute: int, text: str) -> str:
    """A user-prompt line at hour 12 UTC on an arbitrary day (all fixtures share
    this hour so the expected local hour is identical regardless of the test
    machine's timezone)."""
    return json.dumps({
        "timestamp": f"{iso_day}T12:{minute:02d}:00+00:00",
        "type": "user", "message": {"content": text},
    })


def test_trend_weekday_and_peak_hour(settings, claude_dir):
    # 2026-07-08 is a Wednesday; put more activity there than on the target day.
    _write(claude_dir, "session-wed.jsonl", [
        _at("2026-07-08", 0, "wednesday morning work on the feature"),
        _at("2026-07-08", 30, "wednesday another prompt in the afternoon"),
    ])
    _write(claude_dir, "session-fri.jsonl", [_at("2026-07-10", 0, "friday single prompt")])
    ingest_mod.ingest(settings)
    ctx = analyzer.build_context(Date(2026, 7, 10), settings)  # Friday

    assert ctx.trend_days == 30
    assert len(ctx.trend) == 30
    by_date = {t.date: t for t in ctx.trend}
    assert by_date["2026-07-10"].prompts == 1
    assert by_date["2026-07-08"].prompts == 2
    assert ctx.most_active_weekday == "Wednesday"
    expected_hour = dtparser.isoparse("2026-07-08T12:00:00+00:00").astimezone().hour
    assert ctx.peak_hour == expected_hour

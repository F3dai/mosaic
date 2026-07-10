"""The coaching loop: plans, commitments, deterministic focus, backlog, weekly review."""

from datetime import date, timedelta

from mosaic.coaching import pipeline
from mosaic.coaching.schemas import (
    AppStat,
    AutomationCandidate,
    DayContext,
    TimelineBlock,
    WorkSession,
)
from mosaic.coaching.scoring import compute_focus
from mosaic.store import repo, rollups
from mosaic.store.db import connect

DAY1 = date(2026, 6, 29)
DAY2 = date(2026, 6, 30)


class _FakeAW:
    def __init__(self, *_a, **_k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def close(self):
        pass


def _ctx(day):
    return DayContext(
        date=day,
        total_active_minutes=120,
        apps=[AppStat(app="Code", minutes=80, title_samples=["a.py"])],
        timeline=[
            TimelineBlock(start=f"{day}T09:00:00", end=f"{day}T10:20:00",
                          app="Code", title="a.py", minutes=80),
        ],
        sessions=[
            WorkSession(start=f"{day}T09:00:00", end=f"{day}T10:20:00",
                        category="Coding", minutes=80, apps=["Code"]),
        ],
    )


def _patch(monkeypatch):
    monkeypatch.setattr(pipeline, "AW", _FakeAW)
    monkeypatch.setattr(pipeline, "build_day_context", lambda _aw, _s, day, **_k: _ctx(day))


def test_plan_reaches_prompt(settings, monkeypatch):
    _patch(monkeypatch)
    repo.set_plan(settings, DAY1, ["ship the risks prototype", "two sourcing emails"])

    pipeline.run(DAY1, settings, provider="mock")

    conn = connect(settings.db_path)
    prompt = conn.execute("SELECT prompt FROM llm_calls ORDER BY id DESC LIMIT 1").fetchone()[0]
    conn.close()
    assert "TODAY'S PRIORITIES" in prompt
    assert "ship the risks prototype" in prompt


def test_commitment_loop(settings, monkeypatch):
    _patch(monkeypatch)

    r1 = pipeline.run(DAY1, settings, provider="mock")
    assert r1.output.narrative.recommendation
    ledger = repo.list_commitments(settings)
    assert len(ledger) == 1 and ledger[0]["status"] == "pending"

    r2 = pipeline.run(DAY2, settings, provider="mock")
    # day 2 judged day 1's commitment (mock always answers "unclear")...
    check = r2.output.narrative.commitment_check
    assert check is not None and check.verdict == "unclear"
    ledger = {c["date"]: c for c in repo.list_commitments(settings)}
    assert ledger[str(DAY1)]["status"] == "unclear"
    assert ledger[str(DAY1)]["evaluated_on"] == str(DAY2)
    # ...and issued its own pending commitment.
    assert ledger[str(DAY2)]["status"] == "pending"


def test_focus_score_is_deterministic(settings, monkeypatch):
    _patch(monkeypatch)
    result = pipeline.run(DAY1, settings, provider="mock")
    assert result.output.narrative.focus_score == compute_focus(_ctx(DAY1)).score


def test_focus_discounts_orchestration():
    fragmented = _ctx(DAY1).model_copy(update={
        "timeline": [
            TimelineBlock(start=f"{DAY1}T09:{i:02d}:00", end=f"{DAY1}T09:{i + 1:02d}:00",
                          app="Code", title="x", minutes=1.0)
            for i in range(59)
        ],
    })
    orchestrated = fragmented.model_copy(update={"claude_code_minutes": 110.0})
    assert compute_focus(orchestrated).score > compute_focus(fragmented).score


def test_automation_backlog_lifecycle(settings):
    c = AutomationCandidate(rank=1, workflow_name="Housing Search Aggregator", description="x")
    repo.upsert_automation_candidates(settings, DAY1, [c])
    repo.set_automation_status(settings, "housing-search-aggregator", "accepted")

    # Recurring on a later day must bump days_seen without clobbering status.
    repo.upsert_automation_candidates(settings, DAY2, [c])
    (entry,) = repo.list_automation_backlog(settings)
    assert entry["days_seen"] == 2
    assert entry["status"] == "accepted"

    repo.set_automation_status(settings, "housing-search-aggregator", "dismissed")
    assert repo.list_automation_backlog(settings) == []
    assert repo.list_automation_backlog(settings, include_dismissed=True)


def test_weekly_review(settings, monkeypatch):
    _patch(monkeypatch)
    monkeypatch.setattr(pipeline.rollups, "ensure_range", lambda *_a, **_k: None)
    end = DAY2
    for i in range(3):
        d = end - timedelta(days=i)
        rollups.upsert(settings, d, _ctx(d), finalized=True)

    result = pipeline.run_week(end, settings, provider="mock")

    out = result.output
    assert out.narrative.horizon == "week"
    expected_focus = compute_focus(_ctx(end)).score  # identical days -> avg == each day
    assert out.narrative.focus_score == expected_focus
    assert repo.get_output(settings, end, horizon="week") is not None
    assert (settings.exports_dir / f"{end}-week.md").exists()

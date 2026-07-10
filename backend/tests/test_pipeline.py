from datetime import date

import pytest

from mosaic.coaching import pipeline
from mosaic.coaching.llm import LLMClient, LLMError
from mosaic.coaching.schemas import AppStat, DayContext, TimelineBlock
from mosaic.store import repo

DAY = date(2026, 6, 30)


class _FakeAW:
    """Stand-in for the AW client — supports the `with AW(...) as aw` protocol."""

    def __init__(self, *_a, **_k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def _fake_ctx(*_args, **_kwargs):
    return DayContext(
        date=DAY,
        total_active_minutes=120,
        apps=[
            AppStat(app="Code", minutes=80, title_samples=["a.py", "b.py"]),
            AppStat(app="Google-chrome", minutes=40, title_samples=["docs"]),
        ],
        timeline=[
            TimelineBlock(start="2026-06-30T09:00:00", end="2026-06-30T10:20:00", app="Code", title="a.py", minutes=80),
        ],
    )


def test_pipeline_mock_persists(settings, monkeypatch):
    monkeypatch.setattr(pipeline, "AW", _FakeAW)
    monkeypatch.setattr(pipeline, "build_day_context", _fake_ctx)

    result = pipeline.run(DAY, settings, provider="mock")

    assert result.output is not None
    assert result.provider == "mock"
    assert result.output.narrative.total_active_minutes == 120

    # persisted to SQLite
    stored = repo.get_output(settings, DAY)
    assert stored is not None and stored.narrative.headline

    # markdown exported
    assert (settings.exports_dir / "2026-06-30.md").exists()


def test_dry_run_skips_llm(settings, monkeypatch):
    monkeypatch.setattr(pipeline, "AW", _FakeAW)
    monkeypatch.setattr(pipeline, "build_day_context", _fake_ctx)

    result = pipeline.run(DAY, settings, dry_run=True)
    assert result.output is None
    assert result.context.total_active_minutes == 120


def test_provider_failure_is_loud(settings, monkeypatch):
    """A failing real provider raises LLMError — nothing mock gets persisted."""
    monkeypatch.setattr(pipeline, "AW", _FakeAW)
    monkeypatch.setattr(pipeline, "build_day_context", _fake_ctx)
    monkeypatch.setattr(
        LLMClient, "_call_claude_code",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("`claude` CLI not found on PATH")),
    )

    with pytest.raises(LLMError, match="claude_code failed"):
        pipeline.run(DAY, settings, provider="claude_code")

    assert repo.get_output(settings, DAY) is None

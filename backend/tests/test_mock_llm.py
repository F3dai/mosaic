from datetime import date

from mosaic.coaching.llm import LLMClient
from mosaic.coaching.schemas import AppStat, CoachingOutput, DayContext
from mosaic.config import ProviderProfile


def test_mock_llm_synthesizes_from_context():
    ctx = DayContext(
        date=date(2026, 6, 30),
        total_active_minutes=100,
        apps=[
            AppStat(app="Code", minutes=70, title_samples=["a.py", "b.py"]),
            AppStat(app="Google-chrome", minutes=30, title_samples=["docs"]),
        ],
    )
    client = LLMClient(ProviderProfile(name="mock", model="mock"))
    out = client.complete(system="x", user=ctx.model_dump_json(), schema=CoachingOutput)

    assert isinstance(out, CoachingOutput)
    assert out.narrative.total_active_minutes == 100
    assert out.narrative.categories  # categorized
    assert out.projects.projects
    # Code has >=2 title samples -> an automation candidate
    assert any(c.evidence.apps == ["Code"] for c in out.automation.candidates)

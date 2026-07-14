"""Reflect pipeline: persistence, provider gating, API shape."""

import json
from datetime import date as Date

import pytest
from fastapi.testclient import TestClient

from mosaic.config import MosaicConfig
from mosaic.reflect import ingest as ingest_mod
from mosaic.reflect.pipeline import run_reflect
from mosaic.store import repo

DAY = Date(2026, 7, 10)


@pytest.fixture
def claude_dir(tmp_path, monkeypatch):
    d = tmp_path / "claude-projects"
    proj = d / "-home-test-Projects-demo"
    proj.mkdir(parents=True)
    (proj / "s.jsonl").write_text(
        json.dumps({"timestamp": "2026-07-10T12:00:00+00:00", "type": "user",
                    "message": {"content": "build the reflect feature end to end"}}) + "\n"
    )
    monkeypatch.setattr(ingest_mod, "claude_projects_dir", lambda: d)
    return d


@pytest.fixture
def reflect_settings(settings):
    settings.__dict__["config"] = MosaicConfig()  # defaults, hermetic from ~/.config
    return settings


def test_run_persists_and_reruns_upsert(reflect_settings, claude_dir):
    res = run_reflect(DAY, reflect_settings)  # mock provider from conftest
    assert res.output is not None
    assert res.run_id is not None
    # exactly one assessment per dimension, canonical order
    dims = [a.dimension for a in res.output.collaboration_style]
    assert dims == ["delegation", "description", "discernment", "diligence"]

    row = repo.get_reflect_run(reflect_settings, DAY)
    assert row is not None and row["provider"] == "mock"
    first_id = row["id"]

    res2 = run_reflect(DAY, reflect_settings)
    assert res2.run_id == first_id  # upsert, not a second row
    assert len(repo.list_reflect_runs(reflect_settings)) == 1


def test_prompt_text_gated_to_local_providers(reflect_settings, claude_dir):
    # mock counts as local → samples included
    res = run_reflect(DAY, reflect_settings, dry_run=False)
    assert res.context.prompt_text_included

    # openrouter is non-local → samples stripped before the prompt is built
    cfg = MosaicConfig()
    assert cfg.reflect.prompt_text_local_only
    reflect_settings.__dict__["config"] = cfg
    dry = run_reflect(DAY, reflect_settings, provider="openrouter", dry_run=True)
    assert dry.context.prompt_samples == []
    assert not dry.context.prompt_text_included


def test_include_prompt_text_off(reflect_settings, claude_dir):
    cfg = MosaicConfig()
    cfg.reflect.include_prompt_text = False
    reflect_settings.__dict__["config"] = cfg
    dry = run_reflect(DAY, reflect_settings, dry_run=True)
    assert dry.context.prompt_samples == []


def test_api_roundtrip(reflect_settings, claude_dir, monkeypatch):
    from mosaic.api import app as app_mod

    monkeypatch.setattr(app_mod, "get_settings", lambda: reflect_settings)
    client = TestClient(app_mod.app)

    assert client.get("/api/reflect").status_code == 404

    r = client.post("/api/reflect/run", json={"date": str(DAY)})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "done" and body["provider"] == "mock"

    r = client.get(f"/api/reflect?date={DAY}")
    assert r.status_code == 200
    data = r.json()
    assert set(data) == {"output", "context", "meta", "history"}
    assert data["meta"]["date"] == str(DAY)
    assert data["context"]["prompts"] == 1
    assert len(data["history"]) == 1

    r = client.get(f"/api/reflect/preview?date={DAY}")
    assert r.status_code == 200
    assert "context" in r.json()

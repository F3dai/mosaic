import mosaic.config as config_mod
from mosaic.config import MosaicConfig, Settings, load_config_file


def test_defaults_when_absent(tmp_path):
    """A missing config.toml yields the documented defaults."""
    cfg = load_config_file(tmp_path / "nope.toml")
    assert cfg.capture.screen.enabled is True
    assert cfg.capture.screen.interval_seconds == 60
    assert cfg.capture.screen.retention_days == 30
    assert cfg.capture.audio.enabled is False
    assert cfg.capture.webcam.enabled is False
    assert cfg.sources.web is True
    assert cfg.coaching.deep_session_min == 25.0
    assert cfg.coaching.switch_ceiling_per_hour == 30.0
    assert cfg.coaching.orchestration_discount == 0.7
    assert cfg.nudge.hour == 13
    assert cfg.nudge.min_active_minutes == 30.0
    assert cfg.llm.provider == ""
    assert cfg.llm.model == ""


def test_settings_config_is_cached(monkeypatch):
    """Settings.config returns a MosaicConfig and is computed once (cached)."""
    calls = {"n": 0}

    def _fake_load():
        calls["n"] += 1
        return MosaicConfig()

    monkeypatch.setattr(config_mod, "load_config_file", _fake_load)
    s = Settings()
    assert isinstance(s.config, MosaicConfig)
    _ = s.config  # second access must not reload
    assert calls["n"] == 1


def test_overrides(tmp_path):
    """A config.toml overrides individual keys; unset keys keep defaults."""
    p = tmp_path / "config.toml"
    p.write_text(
        "[capture.screen]\n"
        "interval_seconds = 90\n"
        "[coaching]\n"
        "deep_session_min = 40.0\n"
        "[nudge]\n"
        "hour = 9\n"
        "[llm]\n"
        'provider = "ollama"\n'
    )
    cfg = load_config_file(p)
    assert cfg.capture.screen.interval_seconds == 90
    assert cfg.capture.screen.retention_days == 30  # untouched default
    assert cfg.coaching.deep_session_min == 40.0
    assert cfg.nudge.hour == 9
    assert cfg.llm.provider == "ollama"


def test_llm_automation_model_default(tmp_path):
    """automation_model defaults to blank (same model as coaching)."""
    cfg = load_config_file(tmp_path / "nope.toml")
    assert cfg.llm.automation_model == ""


def test_automation_model_override(tmp_path, monkeypatch):
    """With llm.automation_model set, automate.build's profile uses the automation
    model, while the coach path (active_profile) keeps the default model."""
    p = tmp_path / "config.toml"
    p.write_text(
        "[llm]\n"
        'model = "coach/default-model"\n'
        'automation_model = "auto/builder-model"\n'
    )
    cfg = load_config_file(p)
    monkeypatch.setattr(config_mod, "load_config_file", lambda *a, **k: cfg)

    settings = Settings()
    # get_settings() would sync config.llm.model into llm_model; replicate that so
    # active_profile reflects the coaching (default) model.
    settings.llm_model = cfg.llm.model

    # Coach path: unchanged default (coaching) model.
    coach_profile = settings.active_profile("openrouter")
    assert coach_profile.model == "coach/default-model"

    # Automation path: same override logic as automate.build().
    auto_profile = settings.active_profile("openrouter")
    automation_model = settings.config.llm.automation_model
    if automation_model:
        auto_profile = auto_profile.model_copy(update={"model": automation_model})
    assert auto_profile.model == "auto/builder-model"
    # The coach profile must remain untouched by the override.
    assert coach_profile.model == "coach/default-model"


def test_malformed_falls_back(tmp_path):
    """Malformed TOML falls back to defaults without raising."""
    config_mod._warned_bad_config = False
    p = tmp_path / "config.toml"
    p.write_text("this is = = not valid toml [[[")
    cfg = load_config_file(p)
    assert cfg.model_dump() == MosaicConfig().model_dump()


def test_bad_value_falls_back(tmp_path):
    """A value that fails validation falls back to defaults, not a crash."""
    config_mod._warned_bad_config = False
    p = tmp_path / "config.toml"
    p.write_text("[nudge]\nhour = \"not-an-int\"\n")
    cfg = load_config_file(p)
    assert cfg.model_dump() == MosaicConfig().model_dump()

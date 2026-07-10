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

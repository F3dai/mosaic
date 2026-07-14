"""Central configuration: XDG paths, settings, and LLM provider profiles.

Settings come from env vars (prefix ``MOSAIC_``) plus ``~/.config/mosaic/mosaic.env``,
which also carries non-prefixed secrets like ``OPENROUTER_API_KEY``.
"""

from __future__ import annotations

import os
import socket
import sys
import tomllib
from functools import cached_property, lru_cache
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


def _xdg(env: str, default: Path) -> Path:
    val = os.environ.get(env)
    return Path(val) if val else default


DATA_DIR = _xdg("XDG_DATA_HOME", Path.home() / ".local" / "share") / "mosaic"
CONFIG_DIR = _xdg("XDG_CONFIG_HOME", Path.home() / ".config") / "mosaic"
ENV_FILE = CONFIG_DIR / "mosaic.env"
CONFIG_FILE = CONFIG_DIR / "config.toml"


_warned_missing_env = False


def load_env_file(path: Path = ENV_FILE) -> None:
    """Load KEY=VALUE lines from mosaic.env into os.environ (without overriding)."""
    global _warned_missing_env
    if not path.exists():
        if not _warned_missing_env:
            _warned_missing_env = True
            print(f"mosaic: {path} not found — running on defaults "
                  "(no LLM provider keys loaded)", file=sys.stderr)
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


# --- Optional nested config (~/.config/mosaic/config.toml) --------------------
# Every default below MUST equal today's hardcoded behaviour: an absent
# config.toml (or absent section/key) leaves the app running exactly as before.


class ScreenCaptureConfig(BaseModel):
    enabled: bool = True
    interval_seconds: int = 60
    retention_days: int = 30
    ocr_lang: str = "eng"
    max_ocr_chars: int = 3000
    resize_width: int = 1280


class AudioCaptureConfig(BaseModel):
    enabled: bool = False
    interval_seconds: int = 300
    whisper_model: str = "small"


class WebcamCaptureConfig(BaseModel):
    enabled: bool = False
    interval_seconds: int = 900


class CaptureConfig(BaseModel):
    screen: ScreenCaptureConfig = ScreenCaptureConfig()
    audio: AudioCaptureConfig = AudioCaptureConfig()
    webcam: WebcamCaptureConfig = WebcamCaptureConfig()


class SourcesConfig(BaseModel):
    """Per-source read toggles."""

    window: bool = True
    web: bool = True
    claude_code: bool = True
    metrics: bool = True
    screen: bool = True


class CoachingConfig(BaseModel):
    deep_session_min: float = 25.0
    switch_ceiling_per_hour: float = 30.0
    orchestration_discount: float = 0.7


class NudgeConfig(BaseModel):
    hour: int = 13
    min_active_minutes: float = 30.0


class LLMConfig(BaseModel):
    provider: str = ""  # blank = use existing Settings.llm_provider default
    model: str = ""  # blank = provider's default (coaching/default model)
    automation_model: str = ""  # blank = use the same model as coaching


class ReflectConfig(BaseModel):
    """Daily AI-collaboration reflection over the user's Claude Code transcripts."""

    enabled: bool = True
    # Send secret-redacted prompt excerpts to the coaching model (needed for
    # task-type classification). Metrics-only when off.
    include_prompt_text: bool = True
    # Even when excerpts are on, only include them for providers that keep text
    # on-machine / on the user's own subscription (claude_code, ollama, mock).
    prompt_text_local_only: bool = True
    max_prompt_samples: int = 25
    model: str = ""  # blank = the active provider's coaching model


class MosaicConfig(BaseModel):
    capture: CaptureConfig = CaptureConfig()
    sources: SourcesConfig = SourcesConfig()
    coaching: CoachingConfig = CoachingConfig()
    nudge: NudgeConfig = NudgeConfig()
    llm: LLMConfig = LLMConfig()
    reflect: ReflectConfig = ReflectConfig()


_warned_bad_config = False


def load_config_file(path: Path = CONFIG_FILE) -> MosaicConfig:
    """Load config.toml into a MosaicConfig; missing/malformed -> defaults.

    A missing file or missing section/key falls back to the documented default.
    Malformed TOML (or a value that fails validation) warns once to stderr and
    yields all-defaults so the app never crashes on a bad config.
    """
    global _warned_bad_config
    if not path.exists():
        return MosaicConfig()
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
        return MosaicConfig.model_validate(data)
    except Exception as exc:  # noqa: BLE001 — never crash on a bad config
        if not _warned_bad_config:
            _warned_bad_config = True
            print(f"mosaic: could not read {path} ({exc}) — using config defaults",
                  file=sys.stderr)
        return MosaicConfig()


class ProviderProfile(BaseModel):
    """How to reach one LLM provider via the OpenAI-compatible API (or the local mock)."""

    name: str
    model: str
    base_url: str | None = None
    api_key_env: str | None = None
    api_key: str | None = None
    supports_strict_schema: bool = True
    strip_think: bool = False  # qwen3 and similar emit <think>...</think>

    def resolved_key(self) -> str:
        if self.api_key:
            return self.api_key
        if self.api_key_env:
            return os.environ.get(self.api_key_env) or "MISSING_KEY"
        return "not-needed"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MOSAIC_", extra="ignore")

    # ActivityWatch
    aw_url: str = "http://127.0.0.1:5600"
    aw_testing_url: str = "http://127.0.0.1:5666"
    hostname: str = socket.gethostname()

    # Coaching LLM — default to claude_code (Claude subscription, no API key)
    # so a fresh install works after `claude auth login`, with nothing to configure.
    llm_provider: str = "claude_code"
    llm_model: str | None = None  # overrides the active profile's model when set

    # Storage
    db_path: Path = DATA_DIR / "mosaic.db"
    exports_dir: Path = DATA_DIR / "exports"
    llm_log_dir: Path = DATA_DIR / "llm"
    screenshots_dir: Path = DATA_DIR / "screenshots"
    automations_dir: Path = DATA_DIR / "automations"
    redaction_path: Path = CONFIG_DIR / "redaction.toml"

    # Optional rich capture
    screenpipe_url: str | None = None

    # Privacy: include a few example window titles to aid project reconstruction?
    send_title_samples: bool = False

    @cached_property
    def config(self) -> MosaicConfig:
        """Nested config from ~/.config/mosaic/config.toml (cached per instance)."""
        return load_config_file()

    def profiles(self) -> dict[str, ProviderProfile]:
        return {
            "openrouter": ProviderProfile(
                name="openrouter",
                base_url=os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
                api_key_env="OPENROUTER_API_KEY",
                model="google/gemini-3.5-flash",
                supports_strict_schema=True,
            ),
            "ollama": ProviderProfile(
                name="ollama",
                base_url="http://127.0.0.1:11434/v1",
                api_key="ollama",
                model="qwen3:8b",
                supports_strict_schema=False,
                strip_think=True,
            ),
            # Headless `claude -p` — uses the Claude Code subscription login in
            # ~/.claude, no API key and no per-token billing.
            "claude_code": ProviderProfile(
                name="claude_code",
                model="sonnet",
                supports_strict_schema=False,
            ),
            "mock": ProviderProfile(name="mock", model="mock"),
        }

    def active_profile(self, override: str | None = None) -> ProviderProfile:
        name = override or self.llm_provider
        profiles = self.profiles()
        if name not in profiles:
            raise ValueError(f"Unknown LLM provider '{name}'. Choose from {list(profiles)}.")
        profile = profiles[name]
        if self.llm_model and name != "mock":
            profile = profile.model_copy(update={"model": self.llm_model})
        return profile

    def ensure_dirs(self) -> None:
        for d in (self.db_path.parent, self.exports_dir, self.llm_log_dir,
                  self.screenshots_dir, self.automations_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    load_env_file()
    settings = Settings()
    # config.toml [llm] applies only when env / mosaic.env didn't set a provider
    # (load_env_file() has already copied mosaic.env into os.environ). Env wins.
    llm = settings.config.llm
    if llm.provider and "MOSAIC_LLM_PROVIDER" not in os.environ:
        settings.llm_provider = llm.provider
    if llm.model and "MOSAIC_LLM_MODEL" not in os.environ:
        settings.llm_model = llm.model
    return settings

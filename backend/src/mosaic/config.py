"""Central configuration: XDG paths, settings, and LLM provider profiles.

Settings come from env vars (prefix ``MOSAIC_``) plus ``~/.config/mosaic/mosaic.env``,
which also carries non-prefixed secrets like ``OPENROUTER_API_KEY``.
"""

from __future__ import annotations

import os
import socket
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


def _xdg(env: str, default: Path) -> Path:
    val = os.environ.get(env)
    return Path(val) if val else default


DATA_DIR = _xdg("XDG_DATA_HOME", Path.home() / ".local" / "share") / "mosaic"
CONFIG_DIR = _xdg("XDG_CONFIG_HOME", Path.home() / ".config") / "mosaic"
ENV_FILE = CONFIG_DIR / "mosaic.env"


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

    # Coaching LLM
    llm_provider: str = "openrouter"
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
    return Settings()

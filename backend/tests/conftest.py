import pytest

from mosaic.config import Settings


@pytest.fixture
def settings(tmp_path):
    """Hermetic settings: temp paths, mock provider, no env, no server."""
    return Settings(
        db_path=tmp_path / "mosaic.db",
        exports_dir=tmp_path / "exports",
        llm_log_dir=tmp_path / "llm",
        redaction_path=tmp_path / "redaction.toml",  # absent -> empty denylist
        llm_provider="mock",
        hostname="testhost",
    )

"""claude_code source: MOSAIC_CLAUDE_PROJECTS_DIR override.

Feed and Reflect both resolve the transcripts directory through
claude_projects_dir(); demo/CI captures rely on this override to avoid
reading real ~/.claude/projects session history (see docs/images/README.md).
"""

from pathlib import Path

from mosaic.sources import claude_code


def test_claude_projects_dir_defaults_to_home(monkeypatch):
    monkeypatch.delenv("MOSAIC_CLAUDE_PROJECTS_DIR", raising=False)
    assert claude_code.claude_projects_dir() == Path.home() / ".claude" / "projects"


def test_claude_projects_dir_honours_override(monkeypatch, tmp_path):
    override = tmp_path / "isolated-claude-projects"
    monkeypatch.setenv("MOSAIC_CLAUDE_PROJECTS_DIR", str(override))
    assert claude_code.claude_projects_dir() == override

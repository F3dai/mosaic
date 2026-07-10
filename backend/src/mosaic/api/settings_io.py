"""Read/write helpers for the two user config files behind the Settings UI.

``config.toml`` (nested :class:`MosaicConfig`) and ``redaction.toml`` (the
:class:`Denylist`) both live in ``~/.config/mosaic``. These helpers validate
posted JSON against the pydantic models and write TOML via tomlkit, preserving
existing comments (and seeding fresh files from the committed examples so a
first write still lands helpful comments). All validation raises pydantic
``ValidationError``; the API layer turns that into an HTTP 422.
"""

from __future__ import annotations

from pathlib import Path

import tomlkit

from ..coaching.redaction import Denylist
from ..config import CONFIG_FILE, MosaicConfig

# Committed templates used to seed comments when a config file is created fresh.
_REPO_ROOT = Path(__file__).parents[4]
_CONFIG_EXAMPLE = _REPO_ROOT / "config" / "config.toml.example"
_REDACTION_EXAMPLE = _REPO_ROOT / "config" / "redaction.toml.example"

# Sections whose changes require a capture/backend service restart to take effect.
_RESTART_SECTIONS = ("capture", "llm")


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge ``override`` onto ``base`` (override wins on scalars)."""
    out = dict(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def _write_nested(container, data: dict) -> None:
    """Set values from ``data`` into a tomlkit container, creating tables as needed.

    Existing keys are updated in place (comments on untouched lines survive);
    missing tables are created.
    """
    for key, val in data.items():
        if isinstance(val, dict):
            sub = container.get(key)
            if not isinstance(sub, dict):
                sub = tomlkit.table()
                container[key] = sub
            _write_nested(sub, val)
        else:
            container[key] = val


def _seed_doc(target: Path, example: Path):
    """Return a tomlkit document to update: existing file, else example, else empty."""
    if target.exists():
        return tomlkit.parse(target.read_text())
    if example.exists():
        return tomlkit.parse(example.read_text())
    return tomlkit.document()


def read_config(path: Path = CONFIG_FILE) -> tuple[MosaicConfig, bool]:
    """Return the effective config for ``path`` plus whether the file exists."""
    from ..config import load_config_file

    return load_config_file(path), path.exists()


def write_config(partial: dict, *, path: Path = CONFIG_FILE) -> tuple[MosaicConfig, bool]:
    """Validate ``partial`` merged onto the current config and write it as TOML.

    Returns the new effective :class:`MosaicConfig` and a ``restart_required``
    flag (True when a capture or llm field changed — those are read by separate
    services at startup and can't be hot-reloaded by the API).

    Raises ``pydantic.ValidationError`` if the merged config is invalid.
    """
    from ..config import load_config_file

    current = load_config_file(path)
    merged = _deep_merge(current.model_dump(), partial or {})
    new = MosaicConfig.model_validate(merged)  # raises ValidationError on bad input

    old_dump, new_dump = current.model_dump(), new.model_dump()
    restart_required = any(old_dump[s] != new_dump[s] for s in _RESTART_SECTIONS)

    doc = _seed_doc(path, _CONFIG_EXAMPLE)
    _write_nested(doc, new_dump)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomlkit.dumps(doc))
    return new, restart_required


def read_redaction(path: Path) -> tuple[Denylist, bool]:
    """Return the current denylist for ``path`` plus whether the file exists.

    A missing file means redaction is DISABLED; the returned Denylist is the
    empty default (matches ``redaction.load_denylist``).
    """
    if not path.exists():
        return Denylist(), False
    return Denylist(**tomlkit.parse(path.read_text())), True


def write_redaction(data: dict, *, path: Path) -> Denylist:
    """Validate ``data`` against :class:`Denylist` and write it as TOML.

    Raises ``pydantic.ValidationError`` if the payload is invalid.
    """
    new = Denylist.model_validate(data or {})  # raises ValidationError on bad input

    doc = _seed_doc(path, _REDACTION_EXAMPLE)
    _write_nested(doc, new.model_dump())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomlkit.dumps(doc))
    return new

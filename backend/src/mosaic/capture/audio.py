"""Audio capture watcher — SKELETON, ships disabled.

Intended design (not yet implemented):
- Record short mic chunks with ``sounddevice`` on a ``config.capture.audio.interval_seconds``
  cadence (default 300s), skipping while AFK like the screen watcher does.
- Transcribe locally with ``faster-whisper`` (model from ``config.capture.audio.whisper_model``,
  default "small"); nothing leaves the machine, no cloud STT.
- Write transcript text (never raw audio) to an ActivityWatch bucket
  ``mosaic-audio_<host>`` so the coaching aggregator can pick it up as another source.

This module exists so the ``[capture.audio]`` config keys and future UI toggles have a
real target. It intentionally adds no heavy deps and writes nothing to AW yet.

TODO: implement mic chunking + local faster-whisper transcription + AW bucket writes.
"""

from __future__ import annotations

import logging

from ..config import get_settings

log = logging.getLogger(__name__)


def run_loop(aw_url: str, hostname: str, interval: int = 300) -> None:
    """Run the audio capture watcher. Currently a disabled skeleton (see module docstring)."""
    if not get_settings().config.capture.audio.enabled:
        log.info("audio capture disabled in config")
        return
    log.warning(
        "audio capture is enabled in config but not yet implemented "
        "(planned: sounddevice mic chunks -> local faster-whisper -> mosaic-audio_%s bucket)",
        hostname,
    )
    return

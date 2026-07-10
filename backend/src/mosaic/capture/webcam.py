"""Webcam capture watcher — SKELETON, ships disabled.

Intended design (not yet implemented):
- Grab a single frame with ``opencv`` every ``config.capture.webcam.interval_seconds``
  (default 900s), skipping while AFK like the screen watcher does.
- Run cheap local analysis on the frame (e.g. presence / posture / away-from-desk);
  NEVER store the raw frame by default — only derived signals leave the function.
- Write those derived signals to an ActivityWatch bucket ``mosaic-webcam_<host>`` so the
  coaching aggregator can pick them up as another source.

This module exists so the ``[capture.webcam]`` config keys and future UI toggles have a
real target. It intentionally adds no heavy deps and writes nothing to AW yet.

TODO: implement opencv frame grab + local presence/analysis + AW bucket writes
(without persisting raw frames).
"""

from __future__ import annotations

import logging

from ..config import get_settings

log = logging.getLogger(__name__)


def run_loop(aw_url: str, hostname: str, interval: int = 900) -> None:
    """Run the webcam capture watcher. Currently a disabled skeleton (see module docstring)."""
    if not get_settings().config.capture.webcam.enabled:
        log.info("webcam capture disabled in config")
        return
    log.warning(
        "webcam capture is enabled in config but not yet implemented "
        "(planned: opencv frame every %ds -> local presence analysis -> "
        "mosaic-webcam_%s bucket, raw frames never stored)",
        interval,
        hostname,
    )
    return

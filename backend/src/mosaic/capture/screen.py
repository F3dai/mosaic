"""Screen capture pipeline: screenshot → tesseract OCR → ActivityWatch.

Design goals:
- Minimal battery impact: 60s interval, skip when AFK, skip when screen unchanged
- Wayland: grim (wlroots) then spectacle (KDE Plasma — KWin lacks zwlr-screencopy)
- macOS / X11: mss (pure-Python, no external tool)
- All data stays local: screenshots saved to ~/.local/share/mosaic/screenshots/,
  events (with image path + OCR text) written to ActivityWatch bucket mosaic-screen_<host>
"""

from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from ..config import get_settings

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Screenshot backends
#
# Wayland compositors only hand pixels to trusted callers, each through its own
# door: wlr-screencopy (grim, wlroots) or KWin's DBus service (spectacle, KDE).
# Everywhere else (macOS, X11) there's a public read-the-screen API, so mss
# does it in pure Python. Each grab function returns image bytes or None; the
# first one that produces a real screenshot at startup becomes THE backend.
# ---------------------------------------------------------------------------


def _grab_grim() -> bytes | None:
    """wlroots compositors (Sway, Hyprland). KWin lacks zwlr-screencopy."""
    try:
        r = subprocess.run(
            ["grim", "-t", "jpeg", "-q", "60", "-"],
            capture_output=True, timeout=8,
        )
        return r.stdout if r.returncode == 0 and r.stdout else None
    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired:
        log.warning("grim timed out")
        return None


def _grab_spectacle() -> bytes | None:
    """KDE Plasma, via KWin's blessed screenshot app."""
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp = f.name
        try:
            r = subprocess.run(
                ["spectacle", "--background", "--nonotify", "--fullscreen", "--output", tmp],
                capture_output=True, timeout=12,
            )
            return Path(tmp).read_bytes() if r.returncode == 0 else None
        finally:
            Path(tmp).unlink(missing_ok=True)
    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired:
        log.warning("spectacle timed out")
        return None


def _grab_mss() -> bytes | None:
    """macOS / X11: pure Python."""
    try:
        import io
        import mss
        from PIL import Image
        with mss.mss() as sct:
            grab = sct.grab(sct.monitors[1])
        img = Image.frombytes("RGB", grab.size, grab.bgra, "raw", "BGRX")
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=75)
        return buf.getvalue()
    except Exception as e:
        log.debug("mss capture error: %s", e)
        return None


def _candidates() -> list[tuple[str, "Callable[[], bytes | None]"]]:
    wayland = os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY")
    if wayland:
        return [("grim", _grab_grim), ("spectacle", _grab_spectacle)]
    return [("mss", _grab_mss)]


def _no_backend_hint() -> str:
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        return ("no working Wayland capture tool — install spectacle (KDE: sudo pacman -S "
                "spectacle) or grim (wlroots: sudo pacman -S grim)")
    if sys.platform == "darwin":
        return ("mss capture failed — grant Screen Recording permission (System Settings → "
                "Privacy & Security → Screen Recording) and check mss is installed (uv sync)")
    return "mss capture failed — check mss is installed (uv sync) and a display is available"


# Resolved on first use: (name, grab_fn) of the first candidate that actually
# produced a screenshot. False = probed everything, nothing works (warned once).
_backend: tuple[str, "Callable[[], bytes | None]"] | None | bool = None


def _screenshot() -> bytes | None:
    """Capture the full screen as image bytes.

    The first call probes the platform's candidates with a real capture and
    pins the winner, so steady-state is a single call to a known-good backend.
    """
    global _backend
    if _backend is None:
        for name, grab in _candidates():
            img = grab()
            if img is not None:
                log.info("Screenshot backend: %s", name)
                _backend = (name, grab)
                return img
        _backend = False
        log.warning("Screenshot disabled: %s. Captures will be skipped.", _no_backend_hint())
    if _backend is False:
        return None
    return _backend[1]()


# ---------------------------------------------------------------------------
# Screenshot persistence
# ---------------------------------------------------------------------------

def _save_to_disk(img_bytes: bytes, ts: datetime) -> str | None:
    """Save screenshot as 1280px-wide JPEG. Returns 'YYYY-MM-DD/HH-MM-SS.jpg' or None."""
    try:
        from PIL import Image
        import io
        settings = get_settings()
        local_ts = ts.astimezone()  # local wall-clock time for file paths
        day_dir = settings.screenshots_dir / local_ts.strftime("%Y-%m-%d")
        day_dir.mkdir(parents=True, exist_ok=True)
        filename = local_ts.strftime("%H-%M-%S.jpg")
        path = day_dir / filename

        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        w, h = img.size
        new_w = settings.config.capture.screen.resize_width
        img = img.resize((new_w, int(h * new_w / w)), Image.LANCZOS)
        img.save(path, "JPEG", quality=75)
        return f"{local_ts.strftime('%Y-%m-%d')}/{filename}"
    except Exception as e:
        log.debug("Failed to save screenshot to disk: %s", e)
        return None


# ---------------------------------------------------------------------------
# Tesseract OCR
# ---------------------------------------------------------------------------

def _ocr(image_bytes: bytes) -> str:
    """Run tesseract on image bytes, return extracted text (capped at config max_ocr_chars)."""
    try:
        from PIL import Image
        import io
        screen_cfg = get_settings().config.capture.screen
        img = Image.open(io.BytesIO(image_bytes)).convert("L")  # grayscale
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            img.save(f.name, "PNG")
            tmp = f.name
        try:
            r = subprocess.run(
                ["tesseract", tmp, "stdout", "--oem", "3", "--psm", "6", "-l", screen_cfg.ocr_lang],
                capture_output=True, text=True, timeout=15,
            )
            return r.stdout.strip()[:screen_cfg.max_ocr_chars]
        finally:
            Path(tmp).unlink(missing_ok=True)
    except FileNotFoundError:
        hint = ("brew install tesseract" if sys.platform == "darwin"
                else "sudo pacman -S tesseract tesseract-data-eng")
        log.debug("tesseract not found — install with: %s", hint)
    except Exception as e:
        log.debug("OCR error: %s", e)
    return ""


# ---------------------------------------------------------------------------
# AFK guard
# ---------------------------------------------------------------------------

def _is_afk(aw_url: str, hostname: str) -> bool:
    """Return True if ActivityWatch reports current status as afk."""
    try:
        import httpx
        from datetime import timedelta
        now = datetime.now(timezone.utc)
        start = (now - timedelta(seconds=90)).isoformat()
        r = httpx.get(
            f"{aw_url}/api/0/buckets/aw-watcher-afk_{hostname}/events",
            params={"start": start, "end": now.isoformat(), "limit": 1},
            timeout=2,
        )
        if r.status_code == 200:
            events = r.json()
            if events:
                return events[0].get("data", {}).get("status") == "afk"
    except Exception:
        pass
    return False


# ---------------------------------------------------------------------------
# AW bucket writer
# ---------------------------------------------------------------------------

def _ensure_bucket(aw_url: str, bucket: str, hostname: str) -> None:
    try:
        import httpx
        httpx.post(
            f"{aw_url}/api/0/buckets/{bucket}",
            json={"id": bucket, "type": "mosaic.screen", "client": "mosaic-screen", "hostname": hostname},
            timeout=3,
        )
    except Exception:
        pass


def _write_event(aw_url: str, bucket: str, text: str, method: str, image_path: str | None = None) -> None:
    try:
        import httpx
        now = datetime.now(timezone.utc)
        data: dict = {"text": text, "method": method, "chars": len(text)}
        if image_path:
            data["image_path"] = image_path
        httpx.post(
            f"{aw_url}/api/0/buckets/{bucket}/events",
            json=[{"timestamp": now.isoformat(), "duration": 60, "data": data}],
            timeout=3,
        )
    except Exception as e:
        log.debug("Failed to write event: %s", e)


# ---------------------------------------------------------------------------
# Capture cycle
# ---------------------------------------------------------------------------

class CaptureResult(NamedTuple):
    text: str
    method: str        # "ocr" | "skip"
    chars: int
    image_path: str | None = None


def capture_once(prev_hash: str = "") -> tuple[CaptureResult, str]:
    """Run one capture cycle. Returns (result, new_hash)."""
    img = _screenshot()
    if img is None:
        return CaptureResult("", "skip", 0), prev_hash

    # Hash first 8KB to detect unchanged screen without full comparison
    h = hashlib.md5(img[:8192]).hexdigest()
    if h == prev_hash:
        return CaptureResult("", "skip", 0), prev_hash

    text = _ocr(img)
    if not text:
        return CaptureResult("", "skip", 0), h

    # Save to disk for the screenshots gallery
    ts = datetime.now(timezone.utc)
    image_path = _save_to_disk(img, ts)

    return CaptureResult(text, "ocr", len(text), image_path), h


# ---------------------------------------------------------------------------
# Retention cleanup
# ---------------------------------------------------------------------------

def _cleanup_old_screenshots(retention_days: int | None = None) -> None:
    """Delete screenshot day-dirs older than retention_days. Runs once at startup."""
    try:
        from datetime import timezone, timedelta
        settings = get_settings()
        if retention_days is None:
            retention_days = settings.config.capture.screen.retention_days
        cutoff = datetime.now(timezone.utc).date() - timedelta(days=retention_days)
        for day_dir in settings.screenshots_dir.iterdir():
            if not day_dir.is_dir():
                continue
            try:
                from datetime import date
                dir_date = date.fromisoformat(day_dir.name)
                if dir_date < cutoff:
                    import shutil
                    shutil.rmtree(day_dir)
                    log.info("Deleted old screenshots: %s", day_dir.name)
            except ValueError:
                pass  # not a date-named dir
    except Exception as e:
        log.debug("Screenshot cleanup error: %s", e)


# ---------------------------------------------------------------------------
# Main watcher loop
# ---------------------------------------------------------------------------

def run_loop(aw_url: str, hostname: str, interval: int | None = None) -> None:
    """Run until interrupted. Captures screen text and writes to AW bucket.

    When ``interval`` is None the cadence comes from config.capture.screen.
    """
    if interval is None:
        interval = get_settings().config.capture.screen.interval_seconds
    bucket = f"mosaic-screen_{hostname}"
    _ensure_bucket(aw_url, bucket, hostname)
    _cleanup_old_screenshots()
    log.info("Screen capture started — bucket=%s interval=%ds", bucket, interval)

    prev_hash = ""
    while True:
        try:
            if _is_afk(aw_url, hostname):
                log.debug("AFK — skipping capture")
                time.sleep(interval)
                continue

            result, prev_hash = capture_once(prev_hash)

            if result.method != "skip":
                _write_event(aw_url, bucket, result.text, result.method, result.image_path)
                log.debug("Captured %d chars via %s (image: %s)", result.chars, result.method, result.image_path)

        except KeyboardInterrupt:
            log.info("Screen capture stopped")
            break
        except Exception as e:
            log.warning("Capture error: %s", e)

        time.sleep(interval)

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
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from ..config import get_settings

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Screenshot backends (Wayland: grim/spectacle subprocess chain; else: mss)
# ---------------------------------------------------------------------------

# Detected once per process; warn once instead of looping silently when broken.
_backend: str | None = None
_warned_capture = False


def _detect_backend() -> str:
    """Pick the capture backend once at startup: 'wayland' or 'mss'."""
    if os.environ.get("XDG_SESSION_TYPE") == "wayland" or os.environ.get("WAYLAND_DISPLAY"):
        return "wayland"
    return "mss"  # macOS, X11


def _screenshot_wayland() -> bytes | None:
    """Capture via grim (Sway, Hyprland), then spectacle (KDE Plasma).

    KWin doesn't expose zwlr-screencopy so grim always fails there.
    """
    # --- grim (wlroots) ---
    try:
        r = subprocess.run(
            ["grim", "-t", "jpeg", "-q", "60", "-"],
            capture_output=True, timeout=8,
        )
        if r.returncode == 0 and r.stdout:
            return r.stdout
    except FileNotFoundError:
        pass
    except subprocess.TimeoutExpired:
        log.warning("grim timed out")

    # --- spectacle (KDE Plasma) ---
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp = f.name
        try:
            r = subprocess.run(
                ["spectacle", "--background", "--nonotify", "--fullscreen", "--output", tmp],
                capture_output=True, timeout=12,
            )
            if r.returncode == 0:
                return Path(tmp).read_bytes()
        finally:
            Path(tmp).unlink(missing_ok=True)
    except FileNotFoundError:
        log.debug("spectacle not found")
    except subprocess.TimeoutExpired:
        log.warning("spectacle timed out")

    return None


def _screenshot_mss() -> bytes | None:
    """Capture via mss (macOS, X11). Returns JPEG bytes or None."""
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


def _screenshot() -> bytes | None:
    """Capture the full screen as image bytes via the detected backend."""
    global _backend, _warned_capture
    if _backend is None:
        _backend = _detect_backend()

    img = _screenshot_wayland() if _backend == "wayland" else _screenshot_mss()

    if img is None and not _warned_capture:
        _warned_capture = True
        if _backend == "wayland":
            log.warning(
                "Screenshot failed — no working Wayland capture tool. Install spectacle "
                "(KDE: sudo pacman -S spectacle) or grim (wlroots: sudo pacman -S grim). "
                "Captures will be skipped until one works."
            )
        elif sys.platform == "darwin":
            log.warning(
                "Screenshot via mss failed — grant Screen Recording permission to this "
                "process (System Settings → Privacy & Security → Screen Recording) and "
                "check that mss is installed (uv sync). Captures will be skipped."
            )
        else:
            log.warning(
                "Screenshot via mss failed — check that mss is installed (uv sync) and a "
                "display is available. Captures will be skipped."
            )
    return img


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
        new_w = 1280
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
    """Run tesseract on image bytes, return extracted text (up to 3000 chars)."""
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(image_bytes)).convert("L")  # grayscale
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            img.save(f.name, "PNG")
            tmp = f.name
        try:
            r = subprocess.run(
                ["tesseract", tmp, "stdout", "--oem", "3", "--psm", "6", "-l", "eng"],
                capture_output=True, text=True, timeout=15,
            )
            return r.stdout.strip()[:3000]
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

def _cleanup_old_screenshots(retention_days: int = 30) -> None:
    """Delete screenshot day-dirs older than retention_days. Runs once at startup."""
    try:
        from datetime import timezone, timedelta
        settings = get_settings()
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

def run_loop(aw_url: str, hostname: str, interval: int = 60) -> None:
    """Run until interrupted. Captures screen text and writes to AW bucket."""
    bucket = f"mosaic-screen_{hostname}"
    _ensure_bucket(aw_url, bucket, hostname)
    _cleanup_old_screenshots(retention_days=30)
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

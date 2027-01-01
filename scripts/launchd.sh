#!/usr/bin/env bash
#
# Render the launchd agents in ../launchd for this user and load them (macOS).
# launchd does not expand ~ or %h, so the /Users/USERNAME placeholders are
# replaced with this machine's uv binary, repo path and home directory.
#
# Usage:  scripts/launchd.sh [--dry-run DIR]
#   --dry-run DIR  render and lint the plists into DIR, load nothing
#
set -euo pipefail
cd "$(dirname "$0")/.."
REPO="$(pwd)"

DEST="$HOME/Library/LaunchAgents"
DRY=0
if [ "${1:-}" = "--dry-run" ]; then
  DRY=1
  DEST="${2:?--dry-run needs a directory}"
fi

UV_BIN="$(command -v uv || true)"
if [ -z "$UV_BIN" ]; then
  echo "uv not found on PATH" >&2
  exit 1
fi

mkdir -p "$DEST" "$HOME/Library/Logs"
DOMAIN="gui/$(id -u)"

for src in launchd/ai.mosaic.*.plist; do
  name="$(basename "$src")"
  label="${name%.plist}"
  out="$DEST/$name"
  sed -e "s|/Users/USERNAME/.local/bin/uv|$UV_BIN|g" \
      -e "s|/Users/USERNAME/Projects/mosaic|$REPO|g" \
      -e "s|/Users/USERNAME|$HOME|g" \
      "$src" > "$out"
  plutil -lint -s "$out"
  if grep -q USERNAME "$out"; then
    echo "$out still holds a USERNAME placeholder" >&2
    exit 1
  fi
  if [ "$DRY" -eq 1 ]; then
    echo "rendered $out"
    continue
  fi
  # bootout first so a re-run picks up changed plists; ignore "not loaded".
  # bootout returns before the service is gone, and bootstrap fails with
  # "5: Input/output error" if it runs too early, so wait for it.
  if launchctl bootout "$DOMAIN/$label" 2>/dev/null; then
    for _ in $(seq 50); do
      launchctl print "$DOMAIN/$label" >/dev/null 2>&1 || break
      sleep 0.1
    done
  fi
  launchctl bootstrap "$DOMAIN" "$out"
  # RunAtLoad alone can leave the job pending ("speculative" spawn), for
  # example when bootstrapped over SSH, so start it explicitly.
  if [ "$(plutil -extract RunAtLoad raw -o - "$out" 2>/dev/null)" = "true" ]; then
    launchctl kickstart "$DOMAIN/$label"
  fi
  echo "loaded $label"
done

#!/usr/bin/env bash
#
# Mosaic one-command setup. Idempotent — safe to re-run.
#   Installs deps, builds the UI, scaffolds config, signs in, starts services.
#
# Usage:  ./scripts/install.sh   (or: make install)
#
set -uo pipefail
cd "$(dirname "$0")/.."
REPO="$(pwd)"

bold() { printf '\033[1m%s\033[0m\n' "$1"; }
ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m•\033[0m %s\n' "$1"; }
err()  { printf '  \033[31m✗\033[0m %s\n' "$1"; }
step() { printf '\n\033[1m▶ %s\033[0m\n' "$1"; }

# --dry-run / --test: exercise the full flow against a throwaway config/data dir,
# force the mock provider (no sign-in), and skip installing/enabling services —
# so it never touches your real ~/.config/mosaic or running units.
DRYRUN=0
for a in "$@"; do case "$a" in --dry-run|--test) DRYRUN=1 ;; esac; done

case "$(uname -s)" in
  Linux)  OS=linux ;;
  Darwin) OS=mac ;;
  *)      OS=other ;;
esac

if [ "$DRYRUN" -eq 1 ]; then
  export XDG_CONFIG_HOME="$(mktemp -d)"
  export XDG_DATA_HOME="$(mktemp -d)"
  bold "Mosaic setup — TEST MODE ($OS)"
  warn "config → $XDG_CONFIG_HOME/mosaic"
  warn "data   → $XDG_DATA_HOME/mosaic"
  warn "no services enabled, no sign-in — your real install is untouched"
else
  bold "Mosaic setup ($OS)"
fi

# --- 1. Prerequisites ------------------------------------------------------
step "Checking prerequisites"
missing=0
need() {  # need <cmd> <install-hint>
  if command -v "$1" >/dev/null 2>&1; then ok "$1"; else err "$1 not found — $2"; missing=1; fi
}
need uv   "install from https://docs.astral.sh/uv/ (curl -LsSf https://astral.sh/uv/install.sh | sh)"
need node "install Node 20+ (Linux: your package manager · mac: brew install node)"
need npm  "ships with Node"
if [ "$missing" -eq 1 ]; then
  err "Install the tools above, then re-run. Aborting."
  exit 1
fi
command -v tesseract >/dev/null 2>&1 && ok "tesseract" || \
  warn "tesseract not found (needed for screenshot OCR) — Linux: sudo pacman -S tesseract tesseract-data-eng · mac: brew install tesseract"

# --- 2. Backend + frontend -------------------------------------------------
step "Installing backend dependencies (uv sync)"
( cd backend && uv sync ) && ok "backend ready"

step "Building the dashboard (npm)"
( cd frontend && npm install && npm run build ) && ok "frontend built"

# --- 3. Config scaffolding (interactive provider pick) ---------------------
step "Configuring ${XDG_CONFIG_HOME:-$HOME/.config}/mosaic"
if [ "$DRYRUN" -eq 1 ]; then
  ( cd backend && uv run mosaic init --provider mock )
else
  ( cd backend && uv run mosaic init )
fi

PROVIDER="$(sed -n 's/^MOSAIC_LLM_PROVIDER=//p' "${XDG_CONFIG_HOME:-$HOME/.config}/mosaic/mosaic.env" 2>/dev/null | tail -1)"

# --- 4. Claude subscription sign-in ---------------------------------------
if [ "${PROVIDER:-}" = "claude_code" ]; then
  step "Claude subscription"
  if command -v claude >/dev/null 2>&1; then
    if claude auth status 2>/dev/null | grep -q '"loggedIn": *true'; then
      ok "already signed in"
    else
      warn "not signed in — launching 'claude auth login' (a browser will open)…"
      claude auth login || warn "sign-in skipped — run 'claude auth login' later"
    fi
  else
    warn "claude CLI not found — install Claude Code, then run 'claude auth login'"
  fi
fi

# --- 5. ActivityWatch check ------------------------------------------------
step "ActivityWatch"
if curl -sf http://127.0.0.1:5600/api/0/info >/dev/null 2>&1; then
  ok "running on :5600"
else
  if [ "$OS" = mac ]; then
    warn "not running — install the app: brew install --cask activitywatch, then launch it"
  else
    warn "not running — install it (Arch: yay -S activitywatch-bin aw-awatcher) and enable its units; see systemd/README.md"
  fi
fi

# --- 6. Background services ------------------------------------------------
step "Background services"
if [ "$DRYRUN" -eq 1 ]; then
  warn "test mode — not installing or enabling any services"
  if [ "$OS" = mac ]; then
    ./scripts/launchd.sh --dry-run "$XDG_CONFIG_HOME/launchd" >/dev/null \
      && ok "launchd plists render and lint (not loaded)" \
      || warn "launchd plists failed to render"
  fi
elif [ "$OS" = linux ] && command -v systemctl >/dev/null 2>&1; then
  mkdir -p "$HOME/.config/systemd/user"
  cp systemd/mosaic-*.service systemd/mosaic-*.timer "$HOME/.config/systemd/user/" 2>/dev/null || true
  systemctl --user daemon-reload
  for unit in mosaic-backend.service mosaic-screen.service \
              mosaic-coach.timer mosaic-nudge.timer mosaic-weekly.timer mosaic-reflect.timer; do
    if systemctl --user enable --now "$unit" >/dev/null 2>&1; then ok "$unit"; else warn "$unit (enable failed — check journalctl --user -u $unit)"; fi
  done
  warn "ActivityWatch units (aw-server, awatcher) are machine-specific — see systemd/README.md"
elif [ "$OS" = mac ]; then
  if ./scripts/launchd.sh; then
    ok "launchd agents loaded (see launchd/README.md)"
  else
    warn "launchd agents failed — see launchd/README.md to install them by hand"
  fi
  warn "Grant Screen Recording permission to the capture process (System Settings → Privacy & Security)"
else
  warn "no systemd — start the backend manually: cd backend && uv run mosaic serve"
fi

# --- 7. Verify -------------------------------------------------------------
step "Health check"
( cd backend && uv run mosaic doctor )

printf '\n'
if [ "$DRYRUN" -eq 1 ]; then
  bold "Test run complete — real install untouched."
  warn "inspect the throwaway config at $XDG_CONFIG_HOME/mosaic, then: rm -rf $XDG_CONFIG_HOME $XDG_DATA_HOME"
else
  bold "Done. Open the dashboard:  http://127.0.0.1:6969"
fi

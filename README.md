# Mosaic

A local-first personal intelligence system: it captures what you do on your computer
onto one unified local timeline (ActivityWatch) and runs an LLM **coaching loop** over
it — you state a plan for the day, the evening coach judges the day against it and
issues **one** concrete recommendation, and a weekly review picks one change for next
week. Capture and storage are 100% local; only the coaching step talks to a model,
and only after a redaction pass (see [Privacy](#privacy)).

## Features (v2)

- **Day plans** — `mosaic plan set "ship risks proto; 2 sourcing emails"`; the coach scores the day against your stated priorities.
- **One-recommendation commitments** — each evening run emits a single recommendation; the next run checks whether you kept it.
- **Weekly review** — `mosaic coach run --horizon week` (or the Sunday timer) reviews the last 7 days and proposes one change.
- **Deterministic focus score** — computed in code from the timeline, not by LLM vibes; components are exposed for explainability.
- **Automation backlog** — repeated workflows the coach spots persist across days; `mosaic automate build <key>` has the LLM draft a real script (saved for review, never executed).
- **Midday nudge** — a 13:00 desktop notification comparing hours-so-far against today's plan.
- **Screenshot capture + OCR** — optional `mosaic capture` watcher feeds screen text into ActivityWatch; the dashboard has a screenshots gallery.
- **Custom metrics** — define and log anything (`mood`, `pushups`, …) onto the same timeline.

## Architecture

```
aw-awatcher / ActivityWatch.app ─┐
aw-watcher-web (browser)         ├─► aw-server (127.0.0.1:5600) ── unified timeline
mosaic capture (screen + OCR)    │            │
custom metrics (mosaic metric)  ─┘            ▼
                          aggregate → redact → focus score → LLM → coaching output
                                              │                        │
                                    FastAPI backend (127.0.0.1:6969) ◄─┘
                                    (serves the built React SPA + /api)
                                              │
                                SQLite + markdown exports
                                (~/.local/share/mosaic/)
```

- `backend/src/mosaic/aw/` — AW read layer + AQL builders
- `backend/src/mosaic/capture/` — screen capture + OCR watcher
- `backend/src/mosaic/coaching/` — aggregate, redaction, scoring, llm (provider-agnostic), prompts, pipeline, automate
- `backend/src/mosaic/store/` — SQLite (runs, plans, commitments, backlog, rollups) + markdown export
- `backend/src/mosaic/api/` — FastAPI routes + static SPA serving
- `frontend/` — Vite + React + TS dashboard (built once, served by the backend)
- `systemd/` — Linux user units; `launchd/` — macOS LaunchAgents

## Setup

### Quick start

Install the prerequisites, then run one command:

```bash
# Prerequisites: uv (Python 3.12), Node 20+, ActivityWatch, tesseract, and the
# `claude` CLI if you'll use the Claude subscription. Install commands below.
git clone <this repo> ~/Projects/mosaic
cd ~/Projects/mosaic
make install
```

`make install` is idempotent and does everything: installs backend + frontend
dependencies, builds the dashboard, scaffolds `~/.config/mosaic` (`config.toml`,
`redaction.toml`, `mosaic.env`), asks which LLM provider to use, signs you into your
Claude subscription (`claude auth login`) if you pick `claude_code`, installs and
starts the background services, and finishes with a `mosaic doctor` health check.
Open **http://127.0.0.1:6969** when it's done. Re-run it any time — it never
overwrites existing config, and `mosaic doctor` tells you what's still missing.

Install the prerequisites it can't install for you (system packages need your
package manager):

```bash
# uv (both platforms)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Linux (Arch)
sudo pacman -S nodejs npm activitywatch grim tesseract tesseract-data-eng
yay -S aw-awatcher                       # Wayland window+AFK watcher

# macOS
brew install node tesseract
brew install --cask activitywatch        # bundles aw-server + window/AFK watchers
```

### Platform notes

- **Linux**: `make install` installs and starts the Mosaic systemd user units. The
  ActivityWatch units (`aw-server`, `awatcher`) are machine-specific — see
  [`systemd/README.md`](systemd/README.md), which also covers masking `aw-qt`.
- **macOS**: start ActivityWatch.app once (add it to Login Items). `make install`
  can't auto-install the LaunchAgents (they need your username) — see
  [`launchd/README.md`](launchd/README.md). Screen capture needs the **Screen
  Recording** permission (System Settings → Privacy & Security).

Prefer to do it by hand? `cd backend && uv sync`, `cd frontend && npm install &&
npm run build`, `uv run mosaic init`, then the platform units above.

### LLM provider config (`~/.config/mosaic/mosaic.env`)

`mosaic init` writes this for you. Settings are env vars with the `MOSAIC_`
prefix; `mosaic.env` also carries non-prefixed secrets. `MOSAIC_LLM_PROVIDER`
selects one of four profiles (default: `claude_code`):

| Provider | What it uses | Needs |
|---|---|---|
| `claude_code` | headless `claude -p` via your Claude Code login (`~/.claude`) — no API key, no per-token billing | `claude` CLI installed and logged in |
| `openrouter` | OpenAI-compatible API, `google/gemini-3.5-flash` | `OPENROUTER_API_KEY` (optional `OPENROUTER_BASE_URL`) |
| `ollama` | local `qwen3:8b` on 127.0.0.1:11434 — zero cloud egress | Ollama running |
| `mock` | canned output for tests/dev | nothing |

```bash
# ~/.config/mosaic/mosaic.env (chmod 600)
MOSAIC_LLM_PROVIDER=claude_code
# MOSAIC_LLM_MODEL=sonnet            # optional: override the profile's model
# OPENROUTER_API_KEY=sk-or-...       # only for the openrouter profile
```

Other useful settings: `MOSAIC_AW_URL` (default `http://127.0.0.1:5600`),
`MOSAIC_SEND_TITLE_SAMPLES` (include sample window titles in prompts; default false).

## Configuration

Mosaic works with **zero config** — every default is baked in, and an empty
`~/.config/mosaic/` runs exactly as shipped. When you want to tune capture intervals,
turn input sources on/off, adjust the focus score, change the nudge time, or pick an LLM
provider from a file, drop an (optional) `~/.config/mosaic/config.toml` next to `mosaic.env`
(template: [`config/config.toml.example`](config/config.toml.example)). The dashboard's
**Settings** tab edits the same file — no hand-editing TOML required. Precedence is
`code default < config.toml < env`.

See **[docs/configuration.md](docs/configuration.md)** for the full reference: every section
and key with its default, the Settings UI, coaching prompt overrides (`config/prompts/`),
redaction, and the disabled-by-default audio/webcam experimental stubs.

## Daily use

Dashboard: **http://127.0.0.1:6969** (the backend serves the built SPA — no separate
dev server). Timers handle the evening coach run (23:30), midday nudge (13:00), and
weekly review (Sunday 18:00); everything is also available from the CLI
(`cd backend && uv run mosaic ...`, or just `mosaic ...` inside the venv):

```
mosaic doctor                                   # health checklist (AW, Ollama, keys)
mosaic plan set "ship risks proto; 2 emails"    # semicolon-separated priorities
mosaic plan show [--date today]
mosaic coach run [--date today] [--horizon day|week]
                 [--provider claude_code|openrouter|ollama|mock] [--dry-run]
mosaic nudge                                    # midday check-in now (desktop notification)
mosaic automate list [--all]                    # persistent automation backlog
mosaic automate build <workflow_key>            # LLM drafts a script (review before running)
mosaic automate dismiss <workflow_key>
mosaic rollup [--days 30]                       # (re)compute day-summary rollups for stats/trends
mosaic metric define mood --type scale --min 1 --max 5 --prompt "Mood?"
mosaic metric log mood 4 --note "..."           # see docs/add-a-metric.md
mosaic metric list
mosaic capture [--interval 60]                  # screen capture watcher (usually via service)
mosaic seed [--date today] [--days 1]           # synthetic data -> testing store (5666)
mosaic serve [--port 6969]                      # run the backend in the foreground
```

`mosaic coach run --dry-run` prints the redacted DayContext that *would* be sent to
the model — no LLM call.

Dev shortcuts (see `Makefile`): `make setup`, `make test`, `make seed`,
`make verify` (seed + mock coaching pass), `make coach PROVIDER=...`, `make serve`.

## Data locations

| What | Where |
|---|---|
| ActivityWatch DB | `~/.local/share/activitywatch/` |
| Mosaic DB (runs, plans, commitments, backlog, rollups, metrics) | `~/.local/share/mosaic/mosaic.db` |
| Daily markdown exports | `~/.local/share/mosaic/exports/<date>.md` |
| LLM call traces | `~/.local/share/mosaic/llm/` |
| Screenshots | `~/.local/share/mosaic/screenshots/` |
| Drafted automation scripts | `~/.local/share/mosaic/automations/` |
| Secrets + config | `~/.config/mosaic/mosaic.env`, `~/.config/mosaic/redaction.toml` |
| Service units | `~/.config/systemd/user/mosaic-*` (Linux), `~/Library/LaunchAgents/ai.mosaic.*` (macOS) |

## Privacy

- **Everything binds to localhost** (AW 5600, backend 6969, Ollama 11434). Nothing listens on the network. AW has no auth, so localhost-only is the security boundary — never bind `0.0.0.0`.
- **Capture + storage never leave the machine.** Screenshots and OCR text stay local.
- **The coaching step is the only egress.** It sends a *redacted, aggregated* DayContext (app names, AFK-filtered timeline blocks, browser domains, your logged metrics) to whichever provider you configured. Window titles are only sampled into prompts if `MOSAIC_SEND_TITLE_SAMPLES` is enabled.
- **Redaction denylist:** `~/.config/mosaic/redaction.toml` (`apps`, `title_regex`, `url_domains`; `drop` or `mask`) is applied *after aggregation, before any prompt or network call*. If the file is missing, redaction is **disabled** and Mosaic warns on every run. Verify with `mosaic coach run --dry-run`.
- **Want zero cloud egress?** `MOSAIC_LLM_PROVIDER=ollama` runs coaching fully locally; `claude_code` keeps traffic within your existing Claude Code session.
- **Automation scripts are never executed by Mosaic** — `automate build` writes them to disk for your review.
- API keys live only in `~/.config/mosaic/mosaic.env` (chmod 600), never in the repo.

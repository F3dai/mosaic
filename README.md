# Mosaic

A local-first personal intelligence system: it captures what you do on your computer
onto one unified local timeline (ActivityWatch) and runs an LLM **coaching layer** over
it — a daily narrative, task → project reconstruction, and a ranked list of
**automation candidates** (repeated workflows worth scripting).

Capture and storage are 100% local. Only the coaching step calls out to a model, and
only after a redaction pass (see [Privacy](#privacy)).

## Status — Phase 1 (laptop only, Arch/KDE/Wayland)

| Piece | State |
|---|---|
| Store: `aw-server-rust` on 127.0.0.1:5600 (systemd user service) | ✅ live |
| Wayland window+AFK capture: `aw-awatcher` | ✅ live |
| Chrome tab capture: `aw-watcher-web` extension | ✅ connected |
| Custom-metric ingestion (`mosaic metric`) | ✅ |
| Coaching: Gemini 3.5 Flash via OpenRouter (default), Ollama / mock fallbacks | ✅ |
| FastAPI backend (`:8000`) | ✅ |
| React dashboard (`:5173`) | ⏳ in progress |
| Screenpipe (rich screen/OCR capture) | deferred (optional) |

## Quickstart

```bash
make setup            # uv sync (backend, Python 3.12) + npm install (frontend)
make doctor           # health checklist: AW, Ollama, OpenRouter key

# Dev loop — no real data or cloud spend needed:
make seed             # inject a synthetic day into the testing store (5666)
make test             # hermetic test suite (mock provider)
make verify           # seed + a coaching pass over it (mock)

# Real coaching over your actual day:
make coach PROVIDER=openrouter      # or: uv run mosaic coach run --date today --provider openrouter

# Run the app:
make serve                          # FastAPI on :8000
cd frontend && npm run dev          # dashboard on :5173 (proxies /api -> :8000)
```

The store + watchers run as **systemd user services** (`mosaic-aw-server`, `mosaic-awatcher`)
and start on login; `aw-qt` is masked so it doesn't fight them. A nightly coaching run can be
enabled with `mosaic-coach.timer`.

## CLI

```
mosaic doctor                                  # health checklist
mosaic seed [--date today] [--url ...]         # synthetic data -> testing store
mosaic metric define mood --type scale --min 1 --max 5 --prompt "Mood?"
mosaic metric log mood 4 --note "..."          # see docs/add-a-metric.md
mosaic metric list
mosaic coach run --date today [--provider openrouter|ollama|mock] [--dry-run]
mosaic serve [--port 8000]
```

`--dry-run` prints the redacted DayContext that *would* be sent to the model — no LLM call.

## Architecture

```
aw-awatcher / aw-watcher-web ─┐
custom metrics (mosaic metric)─┼─► aw-server-rust (127.0.0.1:5600) ── unified timeline
                               │            │
                               │   aggregate (AQL) → redact → LLM → CoachingOutput
                               │            │                         │
                               │       FastAPI (:8000) ◄──────────────┘ SQLite + markdown
                               │            │
                               │      React dashboard (:5173)
```

- `backend/src/mosaic/aw/` — AW read layer + AQL builders
- `backend/src/mosaic/ingest/` — custom-metric define/log
- `backend/src/mosaic/coaching/` — aggregate, redaction, llm (provider-agnostic), prompts, pipeline
- `backend/src/mosaic/store/` — SQLite (runs, llm_calls, metric_defs) + markdown export
- `backend/src/mosaic/api/` — FastAPI routes
- `frontend/` — Vite + React + TS dashboard

## Data locations

| What | Where |
|---|---|
| ActivityWatch DB | `~/.local/share/activitywatch/aw-server-rust/` |
| Mosaic DB (runs, metrics, LLM traces) | `~/.local/share/mosaic/mosaic.db` |
| Daily markdown exports | `~/.local/share/mosaic/exports/<date>.md` |
| Secrets + config | `~/.config/mosaic/mosaic.env`, `~/.config/mosaic/redaction.toml` |
| systemd user units | `~/.config/systemd/user/mosaic-*` |
| aw-qt mask | `~/.config/autostart/aw-qt.desktop` |

## Privacy

- **Everything binds to localhost** (AW 5600, backend 8000, Ollama 11434). Nothing listens on the network. AW has no auth, so localhost-only is the security boundary — never bind `0.0.0.0`.
- **Capture + storage never leave the machine.**
- **The coaching step is the only egress.** By default it sends a *redacted, aggregated* DayContext (app names, AFK-filtered timeline blocks with titles, browser domains, your logged metrics) to **Gemini 3.5 Flash via OpenRouter**. Window/tab **titles are included** by default because they drive project reconstruction — sensitive ones are filtered by the denylist.
- **Redaction denylist:** `~/.config/mosaic/redaction.toml` (`apps`, `title_regex`, `url_domains`; `drop` or `mask`) is applied *after aggregation, before any prompt or network call*. Verify with `mosaic coach run --dry-run`.
- **Want zero cloud egress?** Run coaching fully locally: `mosaic coach run --provider ollama` (uses `qwen3:8b` on your machine), or set `MOSAIC_LLM_PROVIDER=ollama`.
- The OpenRouter key lives only in `~/.config/mosaic/mosaic.env` (chmod 600), never in the repo.

# Configuration

Mosaic runs **zero-config**: with nothing in `~/.config/mosaic/` it uses the built-in
defaults documented below and behaves exactly as it does out of the box. Everything on
this page is optional — reach for it only when you want to change a default, wire up an
LLM provider, or tighten what leaves the machine.

Four files live in the config directory (`$XDG_CONFIG_HOME/mosaic/`, usually
`~/.config/mosaic/`), each independently optional:

| File | Purpose | Absent means |
|---|---|---|
| `config.toml` | Nested settings (capture, sources, coaching, nudge, llm) | all defaults below |
| `mosaic.env` | `MOSAIC_`-prefixed settings + secrets (API keys) | no provider keys loaded |
| `redaction.toml` | Privacy denylist applied before any LLM call | **redaction disabled** (warns) |
| `prompts/*.md` | Coaching system-prompt overrides | baked-in prompts used |

## Precedence

For every setting the rule is:

```
code default  <  config.toml  <  environment (MOSAIC_* / mosaic.env)
```

- Nested values in `config.toml` (`[capture]`, `[sources]`, `[coaching]`, `[nudge]`)
  override the built-in defaults.
- The `[llm]` `provider`/`model` in `config.toml` are the one place env **always wins**:
  they apply *only* when `MOSAIC_LLM_PROVIDER` / `MOSAIC_LLM_MODEL` are unset (in the real
  environment or in `mosaic.env`, which is loaded into the environment at startup).
- A missing file, section, or key silently falls back to the default. Malformed TOML (or a
  value that fails validation) prints one warning to stderr and falls back to all-defaults —
  Mosaic never crashes on a bad config.

## `config.toml`

Optional. A committed, fully-commented template lives at
[`config/config.toml.example`](../config/config.toml.example) — copy it and edit:

```bash
cp ~/Projects/mosaic/config/config.toml.example ~/.config/mosaic/config.toml
```

Every key is optional; omit any you don't want to change. All defaults below equal the
current hardcoded behaviour.

### `[capture.screen]` — screenshot + OCR watcher

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Periodic screenshots + OCR into the timeline |
| `interval_seconds` | `60` | Seconds between screen captures |
| `retention_days` | `30` | Days to keep screenshots before pruning |
| `ocr_lang` | `"eng"` | Tesseract language code for OCR |
| `max_ocr_chars` | `3000` | Cap on OCR text stored per screenshot |
| `resize_width` | `1280` | Downscale captures to this width before OCR |

### `[capture.audio]` — **experimental, not yet implemented**

Ships disabled. These keys are read and surfaced in the Settings UI but the audio watcher
is a stub — enabling it does nothing yet.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Periodic mic capture + local Whisper transcription |
| `interval_seconds` | `300` | Seconds between audio captures |
| `whisper_model` | `"small"` | Whisper model size |

### `[capture.webcam]` — **experimental, not yet implemented**

Ships disabled; also a stub.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Periodic webcam snapshots |
| `interval_seconds` | `900` | Seconds between webcam captures |

### `[sources]` — per-source read toggles

Turn any input off without uninstalling anything. Controls which signals the coaching
pipeline is allowed to read.

| Key | Default | Source |
|---|---|---|
| `window` | `true` | ActivityWatch window/app activity |
| `web` | `true` | Browser URL/domain activity |
| `claude_code` | `true` | Claude Code session activity |
| `metrics` | `true` | Derived focus/switch metrics |
| `screen` | `true` | Screenshot/OCR source |

### `[coaching]` — focus-score tuning

Inputs to the deterministic (code-computed) focus score.

| Key | Default | Meaning |
|---|---|---|
| `deep_session_min` | `25.0` | Minutes of uninterrupted work counted as "deep" |
| `switch_ceiling_per_hour` | `30.0` | Context switches/hour treated as the busy ceiling |
| `orchestration_discount` | `0.7` | Weight discount (0–1) for orchestration-style switching |

### `[nudge]` — midday check-in

| Key | Default | Meaning |
|---|---|---|
| `hour` | `13` | Local hour (0–23) to send the daily nudge |
| `min_active_minutes` | `30.0` | Skip the nudge below this much active time |

### `[llm]` — provider selection via config file

| Key | Default | Meaning |
|---|---|---|
| `provider` | `""` | Blank = keep the `Settings` default (`openrouter`); env still wins |
| `model` | `""` | Blank = use the provider profile's default model |

These are a file-based alternative to `MOSAIC_LLM_PROVIDER` / `MOSAIC_LLM_MODEL`. The env
vars override them (see [Precedence](#precedence)).

### `[reflect]` — daily AI-collaboration reflection

Nightly analysis of your own Claude Code sessions (`~/.claude/projects`), surfaced on the
Reflect tab. Runs at 23:45 alongside the other timers.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Turn the nightly Reflect run off entirely |
| `include_prompt_text` | `true` | Send secret-redacted prompt excerpts to the coaching model for task-type classification; metrics-only when `false` |
| `prompt_text_local_only` | `true` | Even with excerpts on, only include them for providers that keep text on-machine or on your own subscription (`claude_code`, `ollama`, `mock`) — cloud APIs get metrics only |
| `max_prompt_samples` | `25` | Cap on prompt excerpts included per day's digest |
| `model` | `""` | Blank = use the active provider's coaching model |

## `mosaic.env` — env vars and secrets

`Settings` is populated from environment variables with the `MOSAIC_` prefix, plus
`~/.config/mosaic/mosaic.env`, which is loaded into the environment at startup (without
overriding anything already set). `mosaic.env` is also where non-prefixed secrets like
`OPENROUTER_API_KEY` live. Keep it `chmod 600`; it is never committed.

```bash
# ~/.config/mosaic/mosaic.env
MOSAIC_LLM_PROVIDER=claude_code
# MOSAIC_LLM_MODEL=sonnet          # optional: override the profile's model
# OPENROUTER_API_KEY=sk-or-...     # only for the openrouter profile
# OPENROUTER_BASE_URL=...          # optional openrouter override
```

### LLM provider profiles

`MOSAIC_LLM_PROVIDER` (or `config.toml` `[llm] provider`) selects one of four profiles;
the default is `openrouter`.

| Provider | What it uses | Needs |
|---|---|---|
| `claude_code` | Headless `claude -p` via your Claude Code login (`~/.claude`) — no API key, no per-token billing. Model `sonnet`. | `claude` CLI installed and logged in |
| `openrouter` | OpenAI-compatible API, `google/gemini-3.5-flash` | `OPENROUTER_API_KEY` (optional `OPENROUTER_BASE_URL`) |
| `ollama` | Local `qwen3:8b` on `127.0.0.1:11434` — zero cloud egress | Ollama running |
| `mock` | Canned output for tests/dev | nothing |

### Other `MOSAIC_` settings

Common ones (see `backend/src/mosaic/config.py` for the full list):

| Env var | Default | Meaning |
|---|---|---|
| `MOSAIC_AW_URL` | `http://127.0.0.1:5600` | ActivityWatch server URL |
| `MOSAIC_LLM_PROVIDER` | `openrouter` | Active provider profile |
| `MOSAIC_LLM_MODEL` | *(profile default)* | Override the active profile's model |
| `MOSAIC_SEND_TITLE_SAMPLES` | `false` | Include a few sample window titles in prompts |
| `MOSAIC_SCREENPIPE_URL` | *(unset)* | Optional richer capture source |
| `MOSAIC_CLAUDE_PROJECTS_DIR` | `~/.claude/projects` | Where Feed/Reflect read Claude Code session transcripts from — override to isolate demo/test captures from your real session history |

Storage paths (`MOSAIC_DB_PATH`, `MOSAIC_EXPORTS_DIR`, `MOSAIC_SCREENSHOTS_DIR`, …) default
under `$XDG_DATA_HOME/mosaic/` (usually `~/.local/share/mosaic/`) and rarely need changing.

## Settings UI

The dashboard (**http://127.0.0.1:6969**) has a **Settings** tab that reads and writes the
same two files — no need to hand-edit TOML:

- **Sources**, **Capture**, **Coaching**, **Nudge**, **LLM** sections map one-to-one to the
  `config.toml` sections above. Saving a section writes `~/.config/mosaic/config.toml`
  (creating it, seeded from the committed template, on first save). While no file exists the
  UI shows the defaults and says so.
- The **Audio** and **Webcam** capture blocks are labelled *experimental — not yet
  implemented* and their fields are disabled.
- Changing **Capture** settings prompts you to restart the capture service
  (`systemctl --user restart mosaic-screen`) to pick them up.
- The **LLM** section notes that `MOSAIC_LLM_PROVIDER` still overrides the file value.
- A **Redaction** section edits `redaction.toml` (see below) and shows a prominent banner
  when redaction is OFF.

## Prompt overrides (`prompts/`)

Mosaic ships two baked-in **system prompts** that steer the LLM coach. Replace either
without touching code by dropping a Markdown file into `~/.config/mosaic/prompts/`:

| File | Used by | Placeholders you must keep |
|---|---|---|
| `day_system.md` | Daily coach | `{horizon}` |
| `week_system.md` | Weekly review | none |

Rules (see [`config/prompts/README.md`](../config/prompts/README.md) for the full guide):

- Absent or empty file → the built-in default is used. Zero-config is byte-for-byte identical.
- Overrides are read **once per process**; restart the backend / re-run the coach after editing.
- `day_system.md` is rendered with `str.format(horizon=…)`: keep the `{horizon}` placeholder
  and **double every literal curly brace** (`{{` / `}}`). A violating override does not crash —
  Mosaic warns once and falls back to the built-in for that run.
- `week_system.md` is used verbatim (no `str.format`), so it takes no placeholders and single
  braces are literal.

To start from the current default safely, dump it and edit
(run from `backend/`, e.g. `cd backend && uv run python - <<'PY' …`):

```bash
python - <<'PY' > ~/.config/mosaic/prompts/day_system.md
from mosaic.coaching.prompts import _SYSTEM; print(_SYSTEM, end="")
PY
```

## Redaction (`redaction.toml`)

Redaction is the privacy chokepoint: a denylist applied **after aggregation, before any
prompt build or network call**. It is the only thing standing between your raw activity and
the LLM provider.

> **If `~/.config/mosaic/redaction.toml` is absent, redaction is DISABLED** — app names,
> window titles, and browser domains go to the model unfiltered, and Mosaic warns on every
> run. Copy the template to enable it:
>
> ```bash
> cp ~/Projects/mosaic/config/redaction.toml.example ~/.config/mosaic/redaction.toml
> ```

The file (a `Denylist`) has these keys:

| Key | Default | Meaning |
|---|---|---|
| `default_action` | `"drop"` | What to do with a match: `"drop"` (remove entirely) or `"mask"` (replace with `[redacted]`, keeping the time block) |
| `apps` | `[]` | App names — case-insensitive substring match |
| `title_regex` | `[]` | Regular expressions matched against window titles |
| `url_domains` | `[]` | Domains matched against browser URLs (glob, e.g. `*.bank.com`) |

```toml
# ~/.config/mosaic/redaction.toml
default_action = "drop"
apps = ["1password", "keepassxc", "bitwarden", "signal"]
title_regex = ["(?i)password", "(?i)\\bOTP\\b", "(?i)secret", "(?i)bank"]
url_domains = ["mail.google.com", "*.bank.com"]
```

Verify what would actually be sent with `mosaic coach run --dry-run`, which prints the
redacted `DayContext` and makes no LLM call. See the [Privacy](../README.md#privacy) section
of the README for the surrounding threat model.

## Data & config file locations

| What | Where |
|---|---|
| Nested config | `~/.config/mosaic/config.toml` |
| Env vars + secrets | `~/.config/mosaic/mosaic.env` (chmod 600) |
| Redaction denylist | `~/.config/mosaic/redaction.toml` |
| Prompt overrides | `~/.config/mosaic/prompts/*.md` |
| Mosaic DB, exports, screenshots, LLM traces | `~/.local/share/mosaic/` |

Both config-dir (`XDG_CONFIG_HOME`) and data-dir (`XDG_DATA_HOME`) locations honour the XDG
environment variables when set.

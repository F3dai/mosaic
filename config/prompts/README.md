# Coaching prompt overrides

Mosaic ships with two baked-in **system prompts** that steer the LLM coach. You can
replace either one — without touching code or rebuilding — by dropping a Markdown file
into your Mosaic config directory:

```
$XDG_CONFIG_HOME/mosaic/prompts/<name>.md   # usually ~/.config/mosaic/prompts/<name>.md
```

If the file is absent (or empty), the built-in default is used. This directory is the same
one that holds `mosaic.env`, `config.toml`, and `redaction.toml`. Zero-config still works:
with no override files present the prompts are byte-for-byte identical to the defaults.

Overrides are read **once per process** (on the first coach run), so restart the backend /
re-run the coach after editing a file to pick up changes.

## Available prompts

| File name        | Used by                     | Placeholders you MUST keep |
|------------------|-----------------------------|----------------------------|
| `day_system.md`  | daily coach (`build`)       | `{horizon}`                |
| `week_system.md` | weekly review (`build_week`)| none                       |

## The brace / placeholder contract (read this before editing)

The **day** prompt is rendered with Python `str.format(horizon=...)`. That has two
consequences for `day_system.md`:

1. **Keep the `{horizon}` placeholder** somewhere in the text. It is substituted with the
   run's horizon (e.g. `day`). Dropping it is fine as long as you never reference it, but
   referencing an unknown `{name}` will fail.
2. **Every literal curly brace must be doubled** — write `{{` and `}}` for a literal `{`
   and `}`. The default prompt embeds JSON shapes like `{{name, minutes, pct}}` for exactly
   this reason. A single `{` that isn't a known placeholder makes `str.format` raise.

If your `day_system.md` violates this contract (missing/typo'd placeholder or an unescaped
brace), Mosaic will **not crash**: it prints one warning to stderr and falls back to the
built-in day prompt for that run.

The **week** prompt (`week_system.md`) is used **verbatim** — it is not `str.format`-ed — so
it takes no placeholders. Write braces exactly as you want them to appear (the shipped
default happens to show doubled braces because it was cloned from the day prompt's JSON
shapes; when you author your own, single braces are literal). There is nothing here that can
raise, so a week override is always used as-is.

## Start from the current default

The easiest way to edit safely is to dump the current built-in to a file and tweak it — this
guarantees you inherit the correct placeholders and brace escaping:

```bash
python - <<'PY' > ~/.config/mosaic/prompts/day_system.md
from mosaic.coaching.prompts import _SYSTEM; print(_SYSTEM, end="")
PY

python - <<'PY' > ~/.config/mosaic/prompts/week_system.md
from mosaic.coaching.prompts import _WEEK_SYSTEM; print(_WEEK_SYSTEM, end="")
PY
```

(Run these from the `backend/` directory, e.g. `cd backend && uv run python - <<'PY' ...`.)

Then edit the resulting file. Keep `{horizon}` and the doubled braces in `day_system.md`,
save, and re-run the coach.

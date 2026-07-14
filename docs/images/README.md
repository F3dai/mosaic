# README images

The main `README.md` references images from this folder:

| File | What | How |
|---|---|---|
| `stats.png` | Hero — trends, focus score, category breakdown | `make shots` (against a seeded instance) |
| `feed.png` `tasks.png` `calendar.png` | Gallery stills | `make shots` |
| `hero.gif` *(optional)* | Animated Feed / day view | Screen-record the live dashboard (see below), then swap it into the hero `<img>` in the top-level README |

`make shots` captures every view (`feed`, `calendar`, `tasks`, `stats`, `reflect`,
`automation`, `screenshots`, `settings`). Only commit the ones with populated
content — on a freshly seeded demo the `automation` and `screenshots` views
are empty, and `settings` shows the local config path, so those are left out
of the README. `reflect.png` isn't in the README gallery yet either: Reflect
reads real Claude Code transcript content (prompt excerpts, project names),
not just synthetic AW events, so a genuinely safe demo shot needs synthetic
transcripts under the isolated `HOME` from the section below, not just a
seeded AW store. Capture one only after confirming no real session content
made it in.

## ⚠️ Use a demo instance, not your real data

Screenshots capture whatever the connected backend shows. Publishing shots of
your **real** dashboard would leak actual activity (window titles, messages,
project names) into the repo. Point the capture at a **seeded** instance first:

```bash
# 1. Seed a testing store with synthetic activity, in an isolated config/data dir
export XDG_CONFIG_HOME=$(mktemp -d)
export XDG_DATA_HOME=$(mktemp -d)
make seed                                   # injects a fake day into the 5666 testing store

# 2. Run a backend against that store, then build+serve the UI
cd backend && XDG_CONFIG_HOME=$XDG_CONFIG_HOME XDG_DATA_HOME=$XDG_DATA_HOME \
  MOSAIC_AW_URL=http://127.0.0.1:5666 uv run mosaic serve

# 3. Capture the stills
make shots BASE=http://localhost:6969       # writes docs/images/<view>.png
```

**The Feed and Reflect views don't respect that isolation.** `claude_code.py`'s
source reader hardcodes `Path.home() / ".claude" / "projects"` — it ignores
`XDG_DATA_HOME`/`XDG_CONFIG_HOME` and always reads your *real* Claude Code
session history (Feed's "Agents (N Claude sessions)" chip, and everything
Reflect shows). Also set `HOME` to an empty directory before step 2 so that
lookup resolves to nothing instead of your real transcripts:

```bash
export HOME=$(mktemp -d)   # in addition to the XDG_* vars above, before `mosaic serve`
```

Diff the screenshot against the previous one before committing — if a Claude
session count or Reflect content shows up where it shouldn't, the isolation
didn't take.

## Recording the hero GIF (do this by hand)

Record ~8–15s of the Feed view (scroll the narrative, hover a session), then
encode to a small GIF:

```bash
# Linux (KDE/Wayland): record with Kooha or Spectacle → Record Screen → mosaic.mp4
ffmpeg -i mosaic.mp4 -vf "fps=12,scale=900:-1:flags=lanczos" f%04d.png
gifski --fps 12 --width 900 -o docs/images/hero.gif f*.png && rm f*.png

# macOS: record with Kap (straight to GIF) or QuickTime → gifski
```

Keep `hero.gif` under ~5 MB so it loads before visitors leave. Capture in the
light "paper" theme for consistency.

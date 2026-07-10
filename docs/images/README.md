# README images

The main `README.md` references images from this folder:

| File | What | How |
|---|---|---|
| `stats.png` | Hero — trends, focus score, category breakdown | `make shots` (against a seeded instance) |
| `feed.png` `tasks.png` `calendar.png` | Gallery stills | `make shots` |
| `hero.gif` *(optional)* | Animated Feed / day view | Screen-record the live dashboard (see below), then swap it into the hero `<img>` in the top-level README |

`make shots` captures every view (`feed`, `calendar`, `tasks`, `stats`, `automation`,
`screenshots`, `settings`). Only commit the ones with populated content — on a
freshly seeded demo the `automation` and `screenshots` views are empty, and
`settings` shows the local config path, so those are left out of the README.

## ⚠️ Use a demo instance, not your real data

Screenshots capture whatever the connected backend shows. Publishing shots of
your **real** dashboard would leak actual activity (window titles, messages,
project names) into the repo. Point the capture at a **seeded** instance first:

```bash
# 1. Seed a testing store with synthetic activity
make seed                                   # injects a fake day into the 5666 testing store

# 2. Run a backend against that store, then build+serve the UI, e.g.
#    MOSAIC_AW_URL=http://127.0.0.1:5666 uv run mosaic serve
#    (or just curate/scrub your real data before capturing)

# 3. Capture the stills
make shots BASE=http://localhost:6969       # writes docs/images/<view>.png
```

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

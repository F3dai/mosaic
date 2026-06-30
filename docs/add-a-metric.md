# Adding a metric

"Add a new metric" is a small, well-defined act in Mosaic: define it once, then log
values. Each metric is one ActivityWatch bucket on the same unified timeline as your
computer activity, so the coaching layer reads it alongside everything else.

## 1. What a metric is

A timestamped reading you record about yourself — mood, sleep quality, whether you
meditated, cups of coffee. In Phase 1 these are **point-in-time** events
(`duration = 0`). Each lands as an event `{metric, kind, value, note}` in the bucket
`mosaic-metric-<id>_<hostname>` (event type `mosaic.metric`), mirrored in the
`metric_defs` table so the dashboard and coach can enumerate it.

## 2. Choose a type

| type | value | example |
|---|---|---|
| `scale` | a number (optionally `--min`/`--max`) | mood 1–5 |
| `toggle` | true/false (`true/1/yes/done` → true) | meditated today |
| `count` | a number | cups of coffee |
| `text` | free text | a one-line note |

## 3. Define it

```bash
mosaic metric define mood --type scale --min 1 --max 5 --prompt "Mood (1-5)?"
mosaic metric define meditate --type toggle --prompt "Meditated today?"
```

`define` creates the AW bucket (idempotent) and records the definition.

## 4. Log values

```bash
mosaic metric log mood 4 --note "after shipping the pipeline"
mosaic metric log meditate true
mosaic metric log mood 3 --at 2026-06-29T22:00:00      # backdate with --at (ISO)
```

`mosaic metric list` shows all definitions. The dashboard can also log via
`POST /api/metrics/{id}/log`.

## 5. Where it goes

- AW event: bucket `mosaic-metric-<id>_<hostname>` on `127.0.0.1:5600`.
- The coaching pass for a day includes that day's metric readings in the DayContext,
  so summaries and trends can reference them.

## 6. Retiring a metric

Stop logging it; the definition and past events remain. (A `mosaic metric delete`
command can be added later if you want to remove the bucket and rows.)

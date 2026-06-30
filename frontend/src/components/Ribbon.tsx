import { useState } from "react";
import type { Timeline } from "../api";
import { categoryColor } from "../api";
import { hhmm, minutesEpoch, dateInWords } from "../util";

interface Props {
  timeline: Timeline;
  focusScore?: number;
  totalActiveMinutes?: number;
}

interface Hover {
  x: number;
  y: number;
  app: string;
  title: string;
  start: string;
  end: string;
  minutes: number;
}

// The Mosaic Ribbon: a proportional strip from the first block start to the
// last block end. Each block is a tile sized by its duration; non-contiguous
// gaps render as empty --bg space so the day's shape stays legible.
export default function Ribbon({
  timeline,
  focusScore,
  totalActiveMinutes,
}: Props) {
  const [hover, setHover] = useState<Hover | null>(null);

  const blocks = timeline.blocks;
  if (blocks.length === 0) {
    return (
      <div className="ribbon-empty">No activity recorded for this day.</div>
    );
  }

  const dayStart = minutesEpoch(blocks[0].start);
  const dayEnd = minutesEpoch(blocks[blocks.length - 1].end);
  const span = Math.max(dayEnd - dayStart, 1);

  // Build segments: tiles for blocks, plus gap fillers between non-contiguous blocks.
  const segments: Array<
    | { kind: "tile"; pct: number; block: Timeline["blocks"][number] }
    | { kind: "gap"; pct: number }
  > = [];

  let cursor = dayStart;
  for (const b of blocks) {
    const s = minutesEpoch(b.start);
    const e = minutesEpoch(b.end);
    if (s > cursor) {
      segments.push({ kind: "gap", pct: ((s - cursor) / span) * 100 });
    }
    segments.push({ kind: "tile", pct: ((e - s) / span) * 100, block: b });
    cursor = Math.max(cursor, e);
  }

  return (
    <div className="ribbon-wrap">
      <div
        className="ribbon"
        role="img"
        aria-label={`Activity ribbon for ${dateInWords(timeline.date)}`}
        onMouseLeave={() => setHover(null)}
      >
        {segments.map((seg, i) => {
          if (seg.kind === "gap") {
            return (
              <div
                key={`gap-${i}`}
                className="ribbon-gap"
                style={{ flexBasis: `${seg.pct}%` }}
                aria-hidden="true"
              />
            );
          }
          const b = seg.block;
          return (
            <div
              key={`tile-${i}`}
              className="ribbon-tile"
              tabIndex={0}
              style={{
                flexBasis: `${seg.pct}%`,
                background: categoryColor(b.category),
                animationDelay: `${Math.min(i * 35, 600)}ms`,
              }}
              aria-label={`${b.app}: ${b.title}, ${hhmm(b.start)} to ${hhmm(
                b.end
              )}, ${Math.round(b.minutes)} minutes`}
              onMouseEnter={(ev) => {
                const r = ev.currentTarget.getBoundingClientRect();
                setHover({
                  x: r.left + r.width / 2,
                  y: r.top,
                  app: b.app,
                  title: b.title,
                  start: b.start,
                  end: b.end,
                  minutes: b.minutes,
                });
              }}
              onFocus={(ev) => {
                const r = ev.currentTarget.getBoundingClientRect();
                setHover({
                  x: r.left + r.width / 2,
                  y: r.top,
                  app: b.app,
                  title: b.title,
                  start: b.start,
                  end: b.end,
                  minutes: b.minutes,
                });
              }}
              onBlur={() => setHover(null)}
            />
          );
        })}
      </div>

      {hover && (
        <div
          className="ribbon-tooltip"
          style={{ left: hover.x, top: hover.y }}
          role="tooltip"
        >
          <div className="tt-app">{hover.app}</div>
          <div className="tt-title">{hover.title}</div>
          <div className="tt-meta mono">
            {hhmm(hover.start)}–{hhmm(hover.end)} · {Math.round(hover.minutes)} min
          </div>
        </div>
      )}

      <div className="ribbon-caption mono">
        <span>{dateInWords(timeline.date)}</span>
        {focusScore !== undefined && (
          <>
            <span className="dot-sep">·</span>
            <span>focus {focusScore}/100</span>
          </>
        )}
        <span className="dot-sep">·</span>
        <span>
          {Math.round(totalActiveMinutes ?? timeline.total_minutes)} min active
        </span>
      </div>
    </div>
  );
}

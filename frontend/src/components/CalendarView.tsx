import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, categoryColor, categoryShade, categoryTint } from "../api";
import { Card, CardSkeleton, Dot, Empty } from "./ui";

const HOUR_PX = 46;
const START_HOUR = 7;
const END_HOUR = 19;
const HOURS = Array.from({ length: END_HOUR - START_HOUR + 1 }, (_, i) => START_HOUR + i);
const GRID_H = HOURS.length * HOUR_PX;
const MIN_BLOCK_H = 22; // keep short sessions legible without over-inflating overlap
const GUTTER = 2; // px between side-by-side blocks

interface CalBlock {
  start: string;
  end: string;
  title: string;
  app: string;
  category: string;
  minutes: number;
}

interface Placed {
  b: CalBlock;
  top: number;
  height: number;
  lane: number;
  lanes: number;
}

function fmtHour(h: number): string {
  if (h === 12) return "12PM";
  if (h === 0) return "12AM";
  return h > 12 ? `${h - 12}PM` : `${h}AM`;
}

function monthLabel(weekStart: string): string {
  const d = new Date(weekStart + "T00:00:00");
  return d.toLocaleDateString("en-US", { month: "long", year: "numeric" });
}

function shiftDate(iso: string, deltaDays: number): string {
  const d = new Date(iso + "T00:00:00");
  d.setDate(d.getDate() + deltaDays);
  return d.toISOString().slice(0, 10);
}

function todayISO(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function dayLabel(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

/**
 * Google-Calendar-style layout: position each block by start time with a readable
 * minimum height, then split any blocks whose (clamped) extents overlap into
 * side-by-side lanes so nothing renders on top of anything else.
 */
function layout(blocks: CalBlock[]): Placed[] {
  const items = blocks
    .map((b) => {
      const s = new Date(b.start);
      const startHour = s.getHours() + s.getMinutes() / 60;
      const top = (startHour - START_HOUR) * HOUR_PX;
      const height = Math.max(MIN_BLOCK_H, (b.minutes / 60) * HOUR_PX);
      return { b, top, height, bottom: top + height };
    })
    .filter((it) => it.bottom > 0 && it.top < GRID_H)
    .sort((a, b) => a.top - b.top || a.bottom - b.bottom);

  const placed: Placed[] = [];
  let cluster: typeof items = [];
  let clusterEnd = -Infinity;

  const flush = () => {
    const laneEnds: number[] = []; // bottom of the last block placed in each lane
    const assigned = cluster.map((it) => {
      let lane = laneEnds.findIndex((end) => end <= it.top + 0.5);
      if (lane === -1) {
        lane = laneEnds.length;
        laneEnds.push(it.bottom);
      } else {
        laneEnds[lane] = it.bottom;
      }
      return { it, lane };
    });
    const lanes = laneEnds.length;
    assigned.forEach(({ it, lane }) =>
      placed.push({ b: it.b, top: it.top, height: it.height, lane, lanes }),
    );
    cluster = [];
    clusterEnd = -Infinity;
  };

  for (const it of items) {
    if (cluster.length && it.top >= clusterEnd) flush();
    cluster.push(it);
    clusterEnd = Math.max(clusterEnd, it.bottom);
  }
  if (cluster.length) flush();
  return placed;
}

export default function CalendarView() {
  const [date, setDate] = useState<string>(todayISO());
  const [mode, setMode] = useState<"day" | "week">("day");
  const { data, isLoading, isError } = useQuery({
    queryKey: ["calendar", date],
    queryFn: () => api.calendar(date),
  });

  const present = new Set<string>();
  data?.days.forEach((d) => d.blocks.forEach((b) => present.add(b.category)));

  const renderDays =
    data && mode === "day" ? data.days.filter((d) => d.date === date) : (data?.days ?? []);
  const cols = `52px repeat(${Math.max(renderDays.length, 1)}, 1fr)`;
  const step = mode === "day" ? 1 : 7;

  return (
    <>
      <div className="view-head">
        <h1 className="page-title">Calendar</h1>
      </div>

      {isLoading && <CardSkeleton lines={8} />}
      {isError && (
        <Card>
          <Empty>Could not load calendar.</Empty>
        </Card>
      )}

      {data && (
        <Card>
          <div className="cal-head">
            <span className="card-title">
              {mode === "day" ? dayLabel(date) : monthLabel(data.week_start)}
            </span>
            <div className="toggle-group">
              <button
                type="button"
                className={mode === "day" ? "active" : ""}
                onClick={() => setMode("day")}
              >
                Day
              </button>
              <button
                type="button"
                className={mode === "week" ? "active" : ""}
                onClick={() => setMode("week")}
              >
                Week
              </button>
              <button type="button" disabled>
                Month
              </button>
            </div>
            <button
              className="icon-btn"
              aria-label={mode === "day" ? "Previous day" : "Previous week"}
              onClick={() => setDate(shiftDate(date, -step))}
            >
              ‹
            </button>
            <button
              className="icon-btn"
              aria-label={mode === "day" ? "Next day" : "Next week"}
              onClick={() => setDate(shiftDate(date, step))}
            >
              ›
            </button>
            <span className="spacer" />
            <div className="legend">
              {[...present].map((c) => (
                <span className="legend-item" key={c}>
                  <Dot color={categoryColor(c)} />
                  {c}
                </span>
              ))}
            </div>
          </div>

          <div className="cal-grid" style={{ gridTemplateColumns: cols }}>
            <div className="cal-corner" />
            {renderDays.map((d) => (
              <div className="cal-col-head" key={d.date}>
                <div className="wd">{d.weekday}</div>
                <div className="dn">{d.day}</div>
              </div>
            ))}

            <div className="cal-body" style={{ gridTemplateColumns: cols }}>
              <div className="cal-gutter" style={{ height: GRID_H }}>
                {HOURS.map((h, i) => (
                  <div className="cal-hour" key={h} style={{ top: i * HOUR_PX }}>
                    {fmtHour(h)}
                  </div>
                ))}
              </div>

              {renderDays.map((d) => (
                <div
                  className="cal-day"
                  key={d.date}
                  style={{ height: GRID_H, backgroundSize: `100% ${HOUR_PX}px` }}
                >
                  {layout(d.blocks as CalBlock[]).map((p, i) => {
                    const w = `calc(${100 / p.lanes}% - ${GUTTER}px)`;
                    const left = `calc(${(100 / p.lanes) * p.lane}% + ${GUTTER / 2}px)`;
                    return (
                      <div
                        className="cal-block"
                        key={i}
                        style={{
                          top: p.top,
                          height: Math.max(MIN_BLOCK_H - GUTTER, p.height - GUTTER),
                          left,
                          width: w,
                          right: "auto",
                          background: categoryTint(p.b.category),
                          color: categoryShade(p.b.category),
                        }}
                        title={`${p.b.title} · ${p.b.app} · ${p.b.minutes}m`}
                      >
                        <span
                          className="bar"
                          style={{ background: categoryColor(p.b.category) }}
                        />
                        <div className="bt">{p.b.title}</div>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </Card>
      )}
    </>
  );
}

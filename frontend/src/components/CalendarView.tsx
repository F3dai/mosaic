import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, categoryColor, categoryShade, categoryTint } from "../api";
import { Panel, PanelSkeleton, Dot, Empty } from "./shared";
import { Button } from "@/components/ui/button";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

const HOUR_PX = 44;
const START_HOUR = 7;
const END_HOUR = 19;
const HOURS = Array.from({ length: END_HOUR - START_HOUR + 1 }, (_, i) => START_HOUR + i);
const GRID_H = HOURS.length * HOUR_PX;
const MIN_BLOCK_H = 20;
const GUTTER = 2;

interface CalBlock {
  start: string; end: string;
  title: string; app: string; category: string; minutes: number;
}
interface Placed {
  b: CalBlock; top: number; height: number; lane: number; lanes: number;
}

function fmtHour(h: number): string {
  if (h === 12) return "12PM";
  if (h === 0) return "12AM";
  return h > 12 ? `${h - 12}PM` : `${h}AM`;
}

function shiftDate(iso: string, d: number): string {
  const dt = new Date(iso + "T00:00:00");
  dt.setDate(dt.getDate() + d);
  return dt.toISOString().slice(0, 10);
}

function todayISO(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function dayLabel(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "numeric",
  });
}

function monthLabel(weekStart: string): string {
  return new Date(weekStart + "T00:00:00").toLocaleDateString("en-US", {
    month: "long", year: "numeric",
  });
}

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
    const laneEnds: number[] = [];
    const assigned = cluster.map((it) => {
      let lane = laneEnds.findIndex((end) => end <= it.top + 0.5);
      if (lane === -1) { lane = laneEnds.length; laneEnds.push(it.bottom); }
      else laneEnds[lane] = it.bottom;
      return { it, lane };
    });
    const lanes = laneEnds.length;
    assigned.forEach(({ it, lane }) =>
      placed.push({ b: it.b, top: it.top, height: it.height, lane, lanes })
    );
    cluster = []; clusterEnd = -Infinity;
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
  const [date, setDate] = useState(todayISO());
  const [mode, setMode] = useState<"day" | "week">("day");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["calendar", date],
    queryFn: () => api.calendar(date),
  });

  const present = new Set<string>();
  data?.days.forEach((d) => d.blocks.forEach((b: CalBlock) => present.add(b.category)));

  const renderDays = data && mode === "day"
    ? data.days.filter((d: { date: string }) => d.date === date)
    : (data?.days ?? []);
  const cols = `48px repeat(${Math.max(renderDays.length, 1)}, 1fr)`;
  const step = mode === "day" ? 1 : 7;

  return (
    <div className="flex flex-col gap-2.5">
      {/* View header */}
      <div className="flex items-center justify-between mb-0.5">
        <h1 className="text-[13px] font-semibold text-muted-foreground uppercase tracking-wider">
          Calendar
        </h1>
      </div>

      {isLoading && <PanelSkeleton rows={8} />}
      {isError && <Panel><Empty>Could not load calendar.</Empty></Panel>}

      {data && (
        <Panel noPad>
          {/* Calendar header */}
          <div className="flex items-center gap-2 px-3 py-2 border-b border-border flex-wrap">
            <span className="text-[13px] font-semibold text-foreground">
              {mode === "day" ? dayLabel(date) : monthLabel(data.week_start)}
            </span>

            {/* Mode toggle */}
            <div className="inline-flex bg-secondary rounded p-0.5 gap-0.5">
              {(["day", "week", "month"] as const).map((m) => (
                <button
                  key={m}
                  onClick={() => m !== "month" && setMode(m as "day" | "week")}
                  disabled={m === "month"}
                  className={cn(
                    "text-[11.5px] font-medium px-2.5 py-0.5 rounded transition-colors capitalize",
                    mode === m
                      ? "bg-card text-foreground shadow-sm"
                      : m === "month"
                      ? "text-muted-foreground/40 cursor-default"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {m}
                </button>
              ))}
            </div>

            {/* Prev / Next */}
            <Button
              variant="ghost"
              size="icon"
              className="h-6 w-6"
              onClick={() => setDate(shiftDate(date, -step))}
            >
              <ChevronLeft size={13} />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="h-6 w-6"
              onClick={() => setDate(shiftDate(date, step))}
            >
              <ChevronRight size={13} />
            </Button>

            {/* Legend */}
            <div className="ml-auto flex gap-3 flex-wrap">
              {[...present].map((c) => (
                <span key={c} className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                  <Dot color={categoryColor(c)} />
                  {c}
                </span>
              ))}
            </div>
          </div>

          {/* Grid */}
          <div className="cal-grid" style={{ gridTemplateColumns: cols }}>
            {/* Column headers */}
            <div className="border-r border-border" />
            {renderDays.map((d: { date: string; weekday: string; day: number }) => (
              <div
                key={d.date}
                className="text-center py-2 border-r border-border last:border-r-0"
              >
                <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {d.weekday}
                </div>
                <div className="text-[15px] font-bold text-foreground">{d.day}</div>
              </div>
            ))}

            {/* Time body */}
            <div className="cal-body" style={{ gridTemplateColumns: cols }}>
              {/* Gutter */}
              <div className="cal-gutter" style={{ height: GRID_H }}>
                {HOURS.map((h, i) => (
                  <div className="cal-hour" key={h} style={{ top: i * HOUR_PX }}>
                    {fmtHour(h)}
                  </div>
                ))}
              </div>

              {renderDays.map((d: { date: string; blocks: CalBlock[] }) => (
                <div
                  key={d.date}
                  className="cal-day"
                  style={{ height: GRID_H, backgroundSize: `100% ${HOUR_PX}px` }}
                >
                  {layout(d.blocks).map((p, i) => {
                    const w = `calc(${100 / p.lanes}% - ${GUTTER}px)`;
                    const left = `calc(${(100 / p.lanes) * p.lane}% + ${GUTTER / 2}px)`;
                    return (
                      <div
                        key={i}
                        className="cal-block"
                        title={`${p.b.title} · ${p.b.app} · ${p.b.minutes}m`}
                        style={{
                          top: p.top,
                          height: Math.max(MIN_BLOCK_H - GUTTER, p.height - GUTTER),
                          left, width: w, right: "auto",
                          background: categoryTint(p.b.category),
                          color: categoryShade(p.b.category),
                        }}
                      >
                        <span className="bar" style={{ background: categoryColor(p.b.category) }} />
                        <div className="bt">{p.b.title}</div>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </Panel>
      )}
    </div>
  );
}

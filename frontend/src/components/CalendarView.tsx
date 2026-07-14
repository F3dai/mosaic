import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, categoryColor, categoryShade, categoryTint, type Screenshot } from "../api";
import { Panel, PanelSkeleton, Dot, Empty } from "./shared";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

const HOUR_PX = 44;
const DEFAULT_START_HOUR = 7;
const DEFAULT_END_HOUR = 19;
const MIN_BLOCK_H = 20;
const GUTTER = 2;
const VISIBLE_HOURS = DEFAULT_END_HOUR - DEFAULT_START_HOUR + 1;
const SCROLL_H = VISIBLE_HOURS * HOUR_PX;

/** Widen the default 7AM-7PM window to cover any block that would otherwise be clipped. */
function hourBounds(days: { blocks: CalBlock[] }[]): { start: number; end: number } {
  let start = DEFAULT_START_HOUR;
  let end = DEFAULT_END_HOUR;
  for (const d of days) {
    for (const b of d.blocks) {
      const s = new Date(b.start);
      const e = new Date(b.end);
      start = Math.min(start, Math.floor(s.getHours()));
      end = Math.max(end, Math.ceil(e.getHours() + e.getMinutes() / 60));
    }
  }
  return { start: Math.max(0, start), end: Math.min(24, end) };
}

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

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", hour12: true });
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

function layout(blocks: CalBlock[], startHour: number, gridH: number): Placed[] {
  const items = blocks
    .map((b) => {
      const s = new Date(b.start);
      const blockStartHour = s.getHours() + s.getMinutes() / 60;
      const top = (blockStartHour - startHour) * HOUR_PX;
      const height = Math.max(MIN_BLOCK_H, (b.minutes / 60) * HOUR_PX);
      return { b, top, height, bottom: top + height };
    })
    .filter((it) => it.bottom > 0 && it.top < gridH)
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

// ---------------------------------------------------------------------------
// Block popup with screenshots
// ---------------------------------------------------------------------------

function screenshotsForBlock(shots: Screenshot[], block: CalBlock): Screenshot[] {
  const start = new Date(block.start).getTime();
  const end = new Date(block.end).getTime();
  return shots.filter((s) => {
    const t = new Date(s.timestamp).getTime();
    return t >= start - 5000 && t <= end + 5000;
  });
}

interface BlockPopupProps {
  block: CalBlock;
  shots: Screenshot[];
  onClose: () => void;
}

function BlockPopup({ block, shots, onClose }: BlockPopupProps) {
  const [active, setActive] = useState(0);
  const blockShots = screenshotsForBlock(shots, block);

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl w-full p-0 overflow-hidden gap-0">
        {/* header */}
        <div
          className="flex items-center gap-2.5 px-4 py-3 border-b border-border"
          style={{ borderLeftWidth: 3, borderLeftColor: categoryColor(block.category) }}
        >
          <Dot color={categoryColor(block.category)} />
          <div className="flex-1 min-w-0">
            <div className="text-[13px] font-semibold text-foreground truncate">{block.title || block.app}</div>
            <div className="text-[11px] text-muted-foreground">
              {fmtTime(block.start)} – {fmtTime(block.end)} · {Math.round(block.minutes)}m · {block.category}
            </div>
          </div>
        </div>

        {blockShots.length === 0 ? (
          <div className="px-4 py-8 text-center text-[12px] text-muted-foreground">
            No screenshots captured during this block.
          </div>
        ) : (
          <div className="flex flex-col gap-0">
            {/* main image */}
            <div className="relative bg-black">
              <img
                src={blockShots[active].image_url}
                alt={fmtTime(blockShots[active].timestamp)}
                className="w-full h-auto block max-h-[420px] object-contain"
              />
              {blockShots.length > 1 && (
                <>
                  {active > 0 && (
                    <button
                      onClick={() => setActive(a => a - 1)}
                      className="absolute left-2 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-black/50 text-white hover:bg-black/75 transition-colors"
                    >
                      <ChevronLeft size={16} />
                    </button>
                  )}
                  {active < blockShots.length - 1 && (
                    <button
                      onClick={() => setActive(a => a + 1)}
                      className="absolute right-2 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-black/50 text-white hover:bg-black/75 transition-colors"
                    >
                      <ChevronRight size={16} />
                    </button>
                  )}
                  <span className="absolute bottom-2 right-2 text-[11px] text-white/70 tabular-nums bg-black/40 px-1.5 py-0.5 rounded">
                    {active + 1}/{blockShots.length}
                  </span>
                </>
              )}
            </div>

            {/* thumbnail strip */}
            {blockShots.length > 1 && (
              <div className="flex gap-1.5 p-2 overflow-x-auto border-t border-border bg-secondary/40">
                {blockShots.map((s, i) => (
                  <button
                    key={s.timestamp}
                    onClick={() => setActive(i)}
                    className={cn(
                      "relative shrink-0 rounded overflow-hidden border transition-all duration-200",
                      i === active ? "border-primary ring-1 ring-primary" : "border-border opacity-60 hover:opacity-100"
                    )}
                    style={{ width: 80, aspectRatio: "16/10" }}
                  >
                    <img src={s.image_url} alt={fmtTime(s.timestamp)} className="w-full h-full object-cover" />
                  </button>
                ))}
              </div>
            )}

            {/* text preview */}
            <div className="px-4 py-2 border-t border-border">
              <p className="text-[11px] text-muted-foreground line-clamp-2">
                {blockShots[active].text_preview}
              </p>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ---------------------------------------------------------------------------
// Main view
// ---------------------------------------------------------------------------

export default function CalendarView() {
  const [date, setDate] = useState(todayISO());
  const [mode, setMode] = useState<"day" | "week">("day");
  const [activeBlock, setActiveBlock] = useState<CalBlock | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["calendar", date],
    queryFn: () => api.calendar(date),
  });

  const { data: shotData } = useQuery({
    queryKey: ["screenshots", date],
    queryFn: () => api.screenshots(date),
    enabled: !!activeBlock,
  });

  const present = new Set<string>();
  data?.days.forEach((d) => d.blocks.forEach((b: CalBlock) => present.add(b.category)));

  const renderDays = data && mode === "day"
    ? data.days.filter((d: { date: string }) => d.date === date)
    : (data?.days ?? []);
  const cols = `48px repeat(${Math.max(renderDays.length, 1)}, 1fr)`;
  const step = mode === "day" ? 1 : 7;

  const { start: startHour, end: endHour } = hourBounds(renderDays);
  const hours = Array.from({ length: endHour - startHour + 1 }, (_, i) => startHour + i);
  const gridH = hours.length * HOUR_PX;

  // Default the scroll position to the original 7AM-7PM window rather than
  // showing the (possibly much taller) full range at once.
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: (DEFAULT_START_HOUR - startHour) * HOUR_PX });
  }, [date, mode, startHour]);

  return (
    <div className="flex flex-col gap-2.5">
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

            <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => setDate(shiftDate(date, -step))}>
              <ChevronLeft size={13} />
            </Button>
            <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => setDate(shiftDate(date, step))}>
              <ChevronRight size={13} />
            </Button>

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
            <div className="border-r border-border" />
            {renderDays.map((d: { date: string; weekday: string; day: number }) => (
              <div key={d.date} className="text-center py-2 border-r border-border last:border-r-0">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">{d.weekday}</div>
                <div className="text-[15px] font-bold text-foreground">{d.day}</div>
              </div>
            ))}

            <div
              ref={scrollRef}
              className="cal-scroll"
              style={{ gridColumn: "1 / -1", maxHeight: SCROLL_H, overflowY: "auto" }}
            >
            <div className="cal-body" style={{ gridTemplateColumns: cols }}>
              <div className="cal-gutter" style={{ height: gridH }}>
                {hours.map((h, i) => (
                  <div className="cal-hour" key={h} style={{ top: i * HOUR_PX }}>{fmtHour(h)}</div>
                ))}
              </div>

              {renderDays.map((d: { date: string; blocks: CalBlock[] }) => (
                <div key={d.date} className="cal-day" style={{ height: gridH, backgroundSize: `100% ${HOUR_PX}px` }}>
                  {layout(d.blocks, startHour, gridH).map((p, i) => {
                    const w = `calc(${100 / p.lanes}% - ${GUTTER}px)`;
                    const left = `calc(${(100 / p.lanes) * p.lane}% + ${GUTTER / 2}px)`;
                    return (
                      <div
                        key={i}
                        className="cal-block cursor-pointer hover:brightness-95 transition-[filter] duration-150"
                        title={`${p.b.title} · ${p.b.app} · ${p.b.minutes}m`}
                        onClick={() => setActiveBlock(p.b)}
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
          </div>
        </Panel>
      )}

      {/* Block popup */}
      {activeBlock && (
        <BlockPopup
          block={activeBlock}
          shots={shotData?.screenshots ?? []}
          onClose={() => setActiveBlock(null)}
        />
      )}
    </div>
  );
}

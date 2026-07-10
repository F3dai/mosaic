import { useState, useRef, useMemo } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import RGL, { WidthProvider, type Layout } from "react-grid-layout";
import { api, categoryColor, fmtDuration, NotFoundError, type Feed, type Screenshot } from "../api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Dot, Empty, Panel, PanelSkeleton } from "./shared";
import {
  Loader2, Play, ArrowUp, ArrowDown, ChevronLeft, ChevronRight, Clock,
  Target, ArrowRight, CheckCircle2, XCircle, MinusCircle, HelpCircle, CalendarRange,
  GripVertical, RotateCcw,
} from "lucide-react";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

const GridLayout = WidthProvider(RGL);

// ---------------------------------------------------------------------------
// Screenshot thumbnail strip
// ---------------------------------------------------------------------------

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", hour12: true });
}

interface PreviewPos { x: number; y: number }

function ShotThumb({ shot }: { shot: Screenshot }) {
  const ref = useRef<HTMLDivElement>(null);
  const [preview, setPreview] = useState<PreviewPos | null>(null);

  const show = () => {
    if (ref.current) {
      const r = ref.current.getBoundingClientRect();
      setPreview({ x: r.left + r.width / 2, y: r.top - 8 });
    }
  };

  return (
    <>
      <div
        ref={ref}
        onMouseEnter={show}
        onMouseLeave={() => setPreview(null)}
        className="shrink-0 rounded overflow-hidden border border-border cursor-pointer transition-[border-color,opacity] duration-150 hover:border-primary/50"
        style={{ width: 64, aspectRatio: "16/10" }}
      >
        <img
          src={shot.image_url}
          alt={fmtTime(shot.timestamp)}
          className="w-full h-full object-cover"
          loading="lazy"
        />
      </div>

      {preview && createPortal(
        <div
          className="fixed z-[9999] pointer-events-none"
          style={{ left: preview.x, top: preview.y, transform: "translate(-50%, -100%)" }}
        >
          <div className="rounded-md overflow-hidden border border-border shadow-2xl animate-in fade-in-0 zoom-in-95 duration-150 origin-bottom">
            <img src={shot.image_url} style={{ width: 300, height: "auto", display: "block" }} />
            <div className="bg-card px-2.5 py-1.5 border-t border-border flex items-center gap-2">
              <span className="text-[11px] font-semibold text-foreground tabular-nums">{fmtTime(shot.timestamp)}</span>
              <span className="text-[10px] text-muted-foreground truncate">{shot.text_preview.slice(0, 55)}</span>
            </div>
          </div>
        </div>,
        document.body
      )}
    </>
  );
}

function ScreenshotStrip({ date }: { date: string }) {
  const { data } = useQuery({
    queryKey: ["screenshots", date],
    queryFn: () => api.screenshots(date),
  });
  const shots = data?.screenshots ?? [];
  if (shots.length === 0) return null;

  return (
    <div className="mt-3 -mx-3 border-t border-border pt-2">
      <div className="px-3 mb-1.5 flex items-center gap-1.5">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          Screen captures
        </span>
        <span className="text-[10px] text-muted-foreground/60 tabular-nums">{shots.length}</span>
      </div>
      <div className="flex flex-wrap gap-1.5 px-3 pb-2">
        {shots.map((s) => <ShotThumb key={s.timestamp} shot={s} />)}
      </div>
    </div>
  );
}

function dayLabel(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "numeric",
  });
}

function fmtAsOf(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", hour12: true });
}

function todayISO(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function shiftDate(iso: string, delta: number): string {
  const dt = new Date(iso + "T00:00:00");
  dt.setDate(dt.getDate() + delta);
  return dt.toISOString().slice(0, 10);
}

function DeltaBadge({ value, suffix = "" }: { value: number; suffix?: string }) {
  if (Math.abs(value) < 0.05) return null;
  const up = value > 0;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 text-[10px] font-semibold tabular-nums",
        up ? "text-emerald-600" : "text-rose-600"
      )}
    >
      {up ? <ArrowUp size={9} /> : <ArrowDown size={9} />}
      {Math.abs(value).toFixed(1)}{suffix}
    </span>
  );
}

function GoalsPanel() {
  const { data, isLoading } = useQuery({ queryKey: ["goals"], queryFn: api.goals });
  if (isLoading || !data) return <PanelSkeleton rows={3} />;

  const totalPct = Math.min(100, (data.total_hours / data.target_hours) * 100);
  const todayPct = Math.min(100, (data.today_hours / data.target_hours) * 100);

  return (
    <Panel title="Weekly Goal">
      <div className="space-y-2.5">
        {/* progress meta */}
        <div className="flex items-baseline justify-between text-[12px]">
          <span className="text-muted-foreground">Total active</span>
          <span>
            <span className="font-semibold text-foreground">{data.total_hours}h</span>
            <span className="text-muted-foreground"> / {data.target_hours}h</span>
          </span>
        </div>

        {/* stacked progress bar */}
        <div
          className="relative h-2 rounded-full overflow-hidden bg-secondary"
          role="progressbar"
          aria-valuenow={Math.round(data.total_hours)}
          aria-valuemax={Math.round(data.target_hours)}
        >
          <div
            className="absolute inset-y-0 left-0 rounded-full"
            style={{ width: `${totalPct}%`, background: "#F5A623" }}
          />
          <div
            className="absolute inset-y-0 left-0 rounded-full"
            style={{ width: `${todayPct}%`, background: "var(--primary)" }}
          />
        </div>

        <div className="flex justify-between text-[11px] text-muted-foreground">
          <span>Today: {data.today_hours}h</span>
          <span>{Math.round(totalPct)}% of week</span>
        </div>
      </div>
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Plan (stated priorities) — the coach judges the day against these
// ---------------------------------------------------------------------------

function PlanPanel({ date }: { date: string }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");

  const { data } = useQuery({ queryKey: ["plan", date], queryFn: () => api.plan(date) });

  const save = useMutation({
    mutationFn: () =>
      api.setPlan(date, draft.split("\n").map((s) => s.trim()).filter(Boolean)),
    onSuccess: () => {
      setEditing(false);
      qc.invalidateQueries({ queryKey: ["plan", date] });
      qc.invalidateQueries({ queryKey: ["feed", date] });
    },
  });

  const priorities = data?.priorities ?? [];

  return (
    <Panel
      title="Today's Plan"
      action={
        !editing && (
          <button
            className="text-[11px] font-medium text-primary hover:underline"
            onClick={() => {
              setDraft(priorities.join("\n"));
              setEditing(true);
            }}
          >
            {priorities.length === 0 ? "Set" : "Edit"}
          </button>
        )
      }
    >
      {editing ? (
        <div className="space-y-2">
          <textarea
            autoFocus
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={"One priority per line, e.g.\nship risks prototype\ntwo sourcing emails"}
            rows={4}
            className="w-full text-[12px] rounded border border-border bg-card px-2 py-1.5 leading-relaxed resize-none focus:outline-none focus:ring-1 focus:ring-primary/40"
          />
          <div className="flex gap-1.5">
            <Button size="sm" className="h-6 text-[11px]" onClick={() => save.mutate()} disabled={save.isPending}>
              {save.isPending ? <Loader2 size={11} className="animate-spin" /> : "Save"}
            </Button>
            <Button size="sm" variant="ghost" className="h-6 text-[11px]" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : priorities.length === 0 ? (
        <p className="text-[11.5px] text-muted-foreground leading-relaxed">
          No plan set. State 1–3 priorities and the evening coach will judge the day
          against them instead of just narrating it.
        </p>
      ) : (
        <ul className="space-y-1.5">
          {priorities.map((p, i) => (
            <li key={i} className="flex items-start gap-2 text-[12px] text-foreground">
              <Target size={11} className="text-primary shrink-0 mt-0.5" />
              <span className="leading-snug">{p}</span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Coaching verdicts: plan review, commitment check, tomorrow's recommendation
// ---------------------------------------------------------------------------

const VERDICT_META: Record<string, { icon: typeof CheckCircle2; cls: string }> = {
  done: { icon: CheckCircle2, cls: "text-emerald-600" },
  kept: { icon: CheckCircle2, cls: "text-emerald-600" },
  partial: { icon: MinusCircle, cls: "text-amber-600" },
  untouched: { icon: XCircle, cls: "text-rose-600" },
  missed: { icon: XCircle, cls: "text-rose-600" },
  unclear: { icon: HelpCircle, cls: "text-muted-foreground" },
};

function VerdictIcon({ verdict }: { verdict: string }) {
  const meta = VERDICT_META[verdict] ?? VERDICT_META.unclear;
  const Icon = meta.icon;
  return <Icon size={12} className={cn("shrink-0 mt-0.5", meta.cls)} />;
}

function CoachVerdicts({ narrative }: { narrative: NonNullable<Feed["narrative"]> }) {
  const cc = narrative.commitment_check;
  const review = narrative.plan_review ?? [];
  const rec = narrative.recommendation;
  if (!cc && review.length === 0 && !rec) return null;

  return (
    <div className="mb-3 space-y-2">
      {cc && (
        <div className="flex items-start gap-2 text-[12px] rounded-md border border-border bg-secondary/30 px-2.5 py-1.5">
          <VerdictIcon verdict={cc.verdict} />
          <div className="min-w-0">
            <span className="font-semibold capitalize">{cc.verdict}</span>
            <span className="text-muted-foreground"> — yesterday's commitment: </span>
            <span className="italic">"{cc.recommendation}"</span>
            {cc.note && <p className="text-[11px] text-muted-foreground mt-0.5">{cc.note}</p>}
          </div>
        </div>
      )}

      {review.length > 0 && (
        <div className="rounded-md border border-border px-2.5 py-1.5 space-y-1">
          {review.map((item, i) => (
            <div key={i} className="flex items-start gap-2 text-[12px]">
              <VerdictIcon verdict={item.verdict} />
              <span className="min-w-0 leading-snug">
                <span className="font-medium">{item.priority}</span>
                <span className="text-muted-foreground">
                  {" "}· {item.verdict}{item.minutes > 0 ? ` (${fmtDuration(item.minutes)})` : ""}
                  {item.note ? ` — ${item.note}` : ""}
                </span>
              </span>
            </div>
          ))}
        </div>
      )}

      {rec && (
        <div className="flex items-start gap-2 text-[12px] rounded-md border border-primary/30 bg-primary/5 px-2.5 py-1.5">
          <ArrowRight size={12} className="text-primary shrink-0 mt-0.5" />
          <span>
            <span className="font-semibold text-primary">Tomorrow:</span>{" "}
            <span className="font-medium">{rec}</span>
          </span>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Weekly review card
// ---------------------------------------------------------------------------

function WeeklyPanel() {
  const { data, isError } = useQuery({
    queryKey: ["weekly"],
    queryFn: api.weekly,
    retry: (count, err) => !(err instanceof NotFoundError) && count < 2,
  });
  if (isError || !data) {
    return (
      <Panel title="Week in review">
        <Empty>No weekly review yet — it generates from a week of activity.</Empty>
      </Panel>
    );
  }
  const n = data.narrative;

  return (
    <Panel title={`Week in review · ${n.date}`}>
      <div className="flex items-start gap-2 mb-1.5">
        <CalendarRange size={13} className="text-primary shrink-0 mt-0.5" />
        <p className="text-[12.5px] font-semibold leading-snug">{n.headline}</p>
      </div>
      <p className="text-[11.5px] text-muted-foreground leading-relaxed mb-2">
        {n.narrative_markdown}
      </p>
      {n.recommendation && (
        <div className="flex items-start gap-2 text-[11.5px] rounded-md border border-primary/30 bg-primary/5 px-2 py-1.5">
          <ArrowRight size={11} className="text-primary shrink-0 mt-0.5" />
          <span>
            <span className="font-semibold text-primary">Next week:</span> {n.recommendation}
          </span>
        </div>
      )}
    </Panel>
  );
}

function DayPanel({ date }: { date: string }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["feed", date],
    queryFn: () => api.feed(date),
  });

  if (isLoading) return <PanelSkeleton rows={6} />;
  if (isError || !data) return <Panel><Empty>Could not load activity.</Empty></Panel>;

  const hasActivity = data.total_minutes > 0;

  const isToday = data.date === todayISO();
  const title = isToday && data.as_of
    ? `${dayLabel(data.date)} · as of ${fmtAsOf(data.as_of)}`
    : dayLabel(data.date);

  const stale = isToday && (data.activity_since_narrative ?? 0) >= 5;

  return (
    <Panel title={title}>
      {data.narrative && (
        <div className="mb-3">
          <p className="text-[13px] font-semibold text-foreground mb-0.5">
            {data.narrative.headline}
          </p>
          <p className="text-[12.5px] text-muted-foreground leading-relaxed">
            {data.narrative.narrative_markdown}
          </p>
          {data.narrative_generated_at && (
            <div className={cn(
              "flex items-center gap-1.5 mt-1.5 text-[10.5px]",
              stale ? "text-amber-600" : "text-muted-foreground/70"
            )}>
              <Clock size={10} />
              <span>Narrative from {fmtAsOf(data.narrative_generated_at)}</span>
              {stale && (
                <span className="font-medium">
                  · {Math.round(data.activity_since_narrative!)} min of activity since — rerun to refresh
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {data.narrative && <CoachVerdicts narrative={data.narrative} />}

      {!hasActivity ? (
        <Empty>No activity yet for today.</Empty>
      ) : (
        <>
          {/* Category chips */}
          {data.categories.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-3">
              {data.categories.map((c) => {
                const delta = data.deltas?.categories.find((d) => d.name === c.name);
                return (
                  <Badge
                    key={c.name}
                    variant="secondary"
                    className="gap-1.5 text-[11.5px] font-medium py-0.5 px-2"
                  >
                    <Dot color={categoryColor(c.name)} />
                    {c.name}: {c.hours}h
                    {delta && <DeltaBadge value={delta.pct_delta} suffix="%" />}
                  </Badge>
                );
              })}
            </div>
          )}

          {/* Stat chips */}
          {data.stats.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-3">
              {data.stats.map((s) => (
                <Badge key={s.label} variant="outline" className="text-[11.5px] py-0.5 px-2">
                  {s.label}: {s.hours}h
                </Badge>
              ))}
              {data.deltas?.focus_score_delta != null && (
                <Badge variant="outline" className="gap-1.5 text-[11.5px] py-0.5 px-2">
                  Focus vs yesterday
                  <DeltaBadge value={data.deltas.focus_score_delta} />
                </Badge>
              )}
            </div>
          )}

          {/* Task rows */}
          {data.tasks.length > 0 && (
            <div className="divide-y divide-border -mx-3">
              {data.tasks.map((t, i) => (
                <div
                  key={`${t.title}-${i}`}
                  className="flex items-center gap-2.5 px-3 py-1.5 hover:bg-secondary/40 transition-colors"
                >
                  <Dot color={categoryColor(t.category)} />
                  <span className="flex-1 text-[12.5px] font-medium truncate">{t.title}</span>
                  {t.project && (
                    <span className="text-[11px] text-muted-foreground shrink-0">{t.project}</span>
                  )}
                  <span className="text-[11px] font-semibold tabular-nums text-muted-foreground shrink-0 bg-secondary rounded px-1.5 py-0.5">
                    {fmtDuration(t.minutes)}
                  </span>
                </div>
              ))}
            </div>
          )}

          <ScreenshotStrip date={data.date} />
        </>
      )}
    </Panel>
  );
}

// ---------------------------------------------------------------------------
// Draggable / resizable dashboard grid
// ---------------------------------------------------------------------------

const GRID_COLS = 12;
const ROW_H = 10;
const LAYOUT_KEY = "mosaic.feed.layout.v2";

// Default arrangement: week-in-review full width up top (so it's no longer
// squashed), the day panel large below-left, plan + goals as a right rail.
const DEFAULT_LAYOUT: Layout[] = [
  { i: "weekly", x: 0, y: 0, w: 12, h: 26, minW: 3, minH: 10 },
  { i: "day", x: 0, y: 26, w: 8, h: 72, minW: 4, minH: 16 },
  { i: "plan", x: 8, y: 26, w: 4, h: 20, minW: 2, minH: 8 },
  { i: "goals", x: 8, y: 46, w: 4, h: 16, minW: 2, minH: 8 },
];

function loadLayout(): Layout[] {
  try {
    const raw = localStorage.getItem(LAYOUT_KEY);
    if (!raw) return DEFAULT_LAYOUT;
    const saved = JSON.parse(raw) as Layout[];
    // Keep only known panels, and fall back for any panel missing from storage.
    const byId = new Map(saved.map((l) => [l.i, l]));
    return DEFAULT_LAYOUT.map((d) => byId.get(d.i) ?? d);
  } catch {
    return DEFAULT_LAYOUT;
  }
}

/** One draggable/resizable cell: a drag grip in the corner, contents scroll. */
function GridCell({ children }: { children: React.ReactNode }) {
  return (
    <div className="group relative h-full overflow-hidden rounded-md">
      <span
        className="mosaic-drag absolute right-1 top-1 z-10 cursor-grab rounded p-0.5 text-muted-foreground/40 opacity-0 transition-opacity hover:text-foreground group-hover:opacity-100 active:cursor-grabbing"
        title="Drag to move"
      >
        <GripVertical size={13} />
      </span>
      <div className="h-full overflow-auto">{children}</div>
    </div>
  );
}

function FeedGrid({ date }: { date: string }) {
  const [layout, setLayout] = useState<Layout[]>(loadLayout);

  const onLayoutChange = (next: Layout[]) => {
    setLayout(next);
    try {
      localStorage.setItem(LAYOUT_KEY, JSON.stringify(next));
    } catch {
      /* storage full / disabled — layout just won't persist */
    }
  };

  const reset = () => {
    localStorage.removeItem(LAYOUT_KEY);
    setLayout(DEFAULT_LAYOUT.map((l) => ({ ...l })));
  };

  const panels = useMemo(
    () => ({
      weekly: <WeeklyPanel />,
      day: <DayPanel date={date} />,
      plan: <PlanPanel date={date} />,
      goals: <GoalsPanel />,
    }),
    [date],
  );

  return (
    <div>
      <div className="mb-1 flex justify-end">
        <button
          onClick={reset}
          className="flex items-center gap-1 text-[10.5px] text-muted-foreground/70 transition-colors hover:text-foreground"
          title="Restore the default panel arrangement"
        >
          <RotateCcw size={10} /> Reset layout
        </button>
      </div>
      <GridLayout
        className="layout"
        layout={layout}
        cols={GRID_COLS}
        rowHeight={ROW_H}
        margin={[12, 12]}
        containerPadding={[0, 0]}
        draggableHandle=".mosaic-drag"
        draggableCancel=".no-drag"
        onLayoutChange={onLayoutChange}
        resizeHandles={["se"]}
        compactType="vertical"
      >
        {(Object.keys(panels) as (keyof typeof panels)[]).map((key) => (
          <div key={key}>
            <GridCell>{panels[key]}</GridCell>
          </div>
        ))}
      </GridLayout>
    </div>
  );
}

export default function FeedView() {
  const qc = useQueryClient();
  const [errorMsg, setErrorMsg] = useState("");
  const [date, setDate] = useState(todayISO());
  const isToday = date === todayISO();

  const coach = useMutation({
    mutationFn: () => api.runCoach(date),
    onMutate: () => setErrorMsg(""),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["feed", date] });
      qc.invalidateQueries({ queryKey: ["goals"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: () => setErrorMsg("Coach run failed — check backend logs"),
  });

  return (
    <div className="flex flex-col gap-2.5">
      {/* View header */}
      <div className="flex items-center justify-between mb-0.5">
        <div className="flex items-center gap-2">
          <h1 className="text-[13px] font-semibold text-muted-foreground uppercase tracking-wider">
            Feed
          </h1>
          <div className="flex items-center gap-0.5">
            <Button variant="ghost" size="icon" className="h-6 w-6"
              onClick={() => setDate((d) => shiftDate(d, -1))}>
              <ChevronLeft size={13} />
            </Button>
            <Button variant="ghost" size="icon" className="h-6 w-6"
              onClick={() => setDate((d) => shiftDate(d, 1))} disabled={isToday}>
              <ChevronRight size={13} />
            </Button>
            {!isToday && (
              <button
                onClick={() => setDate(todayISO())}
                className="text-[11px] text-muted-foreground hover:text-foreground px-1.5 transition-colors"
              >
                Today
              </button>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {errorMsg && (
            <span className="text-[11.5px] text-destructive">{errorMsg}</span>
          )}
          <Button
            size="sm"
            onClick={() => coach.mutate()}
            disabled={coach.isPending}
            className={cn("h-7 text-[12px] gap-1.5", coach.isPending && "opacity-70")}
          >
            {coach.isPending ? (
              <Loader2 size={12} className="animate-spin" />
            ) : (
              <Play size={12} />
            )}
            {coach.isPending ? "Running…" : isToday ? "Run coach" : "Regenerate"}
          </Button>
        </div>
      </div>

      {/* Movable / resizable panels — drag the grip, resize from the corner */}
      <FeedGrid date={date} />
    </div>
  );
}

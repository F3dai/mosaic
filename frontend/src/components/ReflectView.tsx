import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, NotFoundError, fmtDuration, type ReflectData } from "../api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Empty, Panel, PanelSkeleton } from "./shared";
import {
  ChevronLeft, ChevronRight, Loader2, Play, Settings2, ShieldAlert, Sparkles,
} from "lucide-react";

// ---- customizable hero tiles ------------------------------------------------

type TileKey = "most_active_day" | "peak_hour" | "sessions" | "time" | "autonomy" | "errors";

const TILE_META: Record<TileKey, string> = {
  most_active_day: "Most active day",
  peak_hour: "Peak hour",
  sessions: "Sessions",
  time: "Time with Claude",
  autonomy: "Autonomy",
  errors: "Tool errors",
};

const DEFAULT_TILES: TileKey[] = ["most_active_day", "peak_hour", "sessions"];
const TILES_KEY = "mosaic:reflect:tiles";

function loadTilePrefs(): TileKey[] {
  try {
    const raw = localStorage.getItem(TILES_KEY);
    if (!raw) return DEFAULT_TILES;
    const parsed = JSON.parse(raw) as string[];
    const valid = parsed.filter((k): k is TileKey => k in TILE_META);
    return valid.length ? valid : DEFAULT_TILES;
  } catch {
    return DEFAULT_TILES;
  }
}

function fmtHour(h: number): string {
  const ampm = h >= 12 ? "PM" : "AM";
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${h12} ${ampm}`;
}

function tileValue(key: TileKey, data: ReflectData, windowSessions: number, windowMinutes: number): string {
  const ctx = data.context;
  switch (key) {
    case "most_active_day": return ctx.most_active_weekday ?? "—";
    case "peak_hour": return ctx.peak_hour != null ? fmtHour(ctx.peak_hour) : "—";
    case "sessions": return String(windowSessions);
    case "time": return fmtDuration(windowMinutes);
    case "autonomy": return `${ctx.autonomy_ratio}×`;
    case "errors": return `${ctx.tool_error_rate}%`;
  }
}

function TileCustomizer({ selected, onChange }: { selected: TileKey[]; onChange: (v: TileKey[]) => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  return (
    <div className="relative" ref={ref}>
      <Button variant="ghost" size="icon" className="h-6 w-6 text-muted-foreground"
              aria-label="Customize tiles" onClick={() => setOpen((v) => !v)}>
        <Settings2 size={13} />
      </Button>
      {open && (
        <div className="absolute right-0 top-full z-10 mt-1 w-52 rounded-md border border-border bg-card p-1 shadow-md">
          {(Object.keys(TILE_META) as TileKey[]).map((k) => {
            const checked = selected.includes(k);
            return (
              <label key={k} className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-[12px] hover:bg-secondary">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(e) => {
                    const next = e.target.checked ? [...selected, k] : selected.filter((x) => x !== k);
                    if (next.length > 0) onChange(next);
                  }}
                  className="accent-primary"
                />
                {TILE_META[k]}
              </label>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ---- hero: tiles + usage trend chart ----------------------------------------

type Metric = "sessions" | "minutes";

function HeroCard({ data }: { data: ReflectData }) {
  const [tiles, setTiles] = useState<TileKey[]>(loadTilePrefs);
  const [metric, setMetric] = useState<Metric>("sessions");
  useEffect(() => localStorage.setItem(TILES_KEY, JSON.stringify(tiles)), [tiles]);

  const trend = data.context.trend;
  const windowSessions = trend.reduce((a, t) => a + t.sessions, 0);
  const windowMinutes = trend.reduce((a, t) => a + t.minutes, 0);
  const rows = trend.map((t) => ({
    date: t.date,
    label: new Date(t.date + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric" }),
    sessions: t.sessions,
    minutes: Math.round(t.minutes),
  }));

  return (
    <Panel noPad>
      <div className="px-3.5 pt-3 pb-1">
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-wrap gap-x-8 gap-y-2.5">
            {tiles.map((k) => (
              <div key={k}>
                <div className="text-[20px] font-semibold leading-tight tracking-tight">
                  {tileValue(k, data, windowSessions, windowMinutes)}
                </div>
                <div className="text-[10.5px] uppercase tracking-wider text-muted-foreground">{TILE_META[k]}</div>
              </div>
            ))}
          </div>
          <TileCustomizer selected={tiles} onChange={setTiles} />
        </div>
      </div>

      <div className="flex items-center justify-between px-3.5 pt-3">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          Your time with Claude · last {data.context.trend_days} days
        </span>
        <div className="flex rounded-md border border-border p-0.5 text-[11px]">
          {(["sessions", "minutes"] as Metric[]).map((m) => (
            <button
              key={m}
              onClick={() => setMetric(m)}
              className={cn(
                "rounded px-2 py-0.5 font-medium capitalize transition-colors",
                metric === m ? "bg-secondary text-foreground" : "text-muted-foreground"
              )}
            >
              {m === "minutes" ? "Time spent" : "Sessions"}
            </button>
          ))}
        </div>
      </div>
      <div className="h-[150px] px-1.5 pb-2 pt-1">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows} margin={{ top: 6, right: 10, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="reflectFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--chart-1, #4C5BD4)" stopOpacity={0.22} />
                <stop offset="100%" stopColor="var(--chart-1, #4C5BD4)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--border)" strokeOpacity={0.6} />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tick={{ fontSize: 9.5 }}
              interval={Math.ceil(rows.length / 6)} />
            <YAxis
              tickLine={false} axisLine={false} tick={{ fontSize: 9.5 }} width={36} allowDecimals={false}
              tickFormatter={(v: number) => (metric === "minutes" ? `${Math.round(v / 60)}h` : String(v))}
            />
            <Tooltip
              contentStyle={{ fontSize: 11, borderRadius: 6, border: "1px solid var(--border)" }}
              formatter={(v: number) => [metric === "minutes" ? fmtDuration(v) : v, metric === "minutes" ? "time" : "sessions"]}
              labelFormatter={(l: string) => l}
            />
            <Area type="monotone" dataKey={metric} stroke="var(--chart-1, #4C5BD4)" strokeWidth={2}
              fill="url(#reflectFill)" dot={false} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

// ---- optimize: Claude Code feature tips --------------------------------------

function Optimize({ data }: { data: ReflectData }) {
  const tips = data.output.automation_tips;
  if (!tips.length) return null;
  return (
    <Panel title={<span className="inline-flex items-center gap-1.5"><Sparkles size={11} /> Ways to save time</span>}>
      <div className="space-y-2">
        {tips.map((t, i) => (
          <div key={i} className="flex items-start gap-2.5">
            <span className="mt-0.5 shrink-0 rounded bg-primary/10 px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-wide text-primary">
              {t.feature}
            </span>
            <span className="text-[12px] leading-snug">
              <b className="font-semibold">{t.tip}</b>{" "}
              {t.why && <span className="text-muted-foreground">{t.why}</span>}
            </span>
          </div>
        ))}
      </div>
    </Panel>
  );
}

// ---- coaching: headline, style chips, findings, one question ----------------

const RATING_DOT: Record<string, string> = {
  strong: "bg-emerald-500", solid: "bg-primary", developing: "bg-amber-500",
};

const KIND_CLS: Record<string, string> = {
  hygiene: "bg-rose-500/12 text-rose-700 dark:text-rose-400",
  efficiency: "bg-amber-500/12 text-amber-700 dark:text-amber-400",
  strength: "bg-emerald-500/12 text-emerald-700 dark:text-emerald-400",
  style: "bg-primary/10 text-primary",
};

function StyleChips({ data }: { data: ReflectData }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5">
      {data.output.collaboration_style.map((d) => (
        <span key={d.dimension} className="inline-flex items-center gap-1.5 text-[12px]" title={d.assessment}>
          <span className={cn("h-[7px] w-[7px] rounded-full", RATING_DOT[d.rating])} />
          <span className="capitalize font-medium">{d.dimension}</span>
        </span>
      ))}
    </div>
  );
}

function Findings({ data }: { data: ReflectData }) {
  const secretDays = data.context.secret_detections ?? [];
  // The deterministic banner below already covers secret detections — drop the
  // model's own "hygiene" finding so the same leak isn't shown twice.
  const findings = data.output.findings.filter((f) => f.kind !== "hygiene");
  if (!findings.length && !secretDays.length) return null;
  return (
    <div className="space-y-1.5">
      {secretDays.length > 0 && (
        <div className="flex items-start gap-2 rounded-md border border-rose-500/25 bg-rose-500/8 px-2.5 py-1.5 text-[11.5px]">
          <ShieldAlert size={12} className="mt-0.5 shrink-0 text-rose-600 dark:text-rose-400" />
          <span>
            <b>Secret detected in a prompt</b> ({secretDays.map((s) => s.kind.split("_").join(" ")).join(", ")}) —
            found locally; the value was never stored or sent. Rotate it if still active.
          </span>
        </div>
      )}
      {findings.map((f, i) => (
        <div key={i} className="flex items-baseline gap-2 text-[12px]">
          <span className={cn("shrink-0 rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide", KIND_CLS[f.kind])}>
            {f.kind}
          </span>
          <span><b className="font-semibold">{f.title}</b>{f.detail && <span className="text-muted-foreground"> — {f.detail}</span>}</span>
        </div>
      ))}
    </div>
  );
}

function Coaching({ data }: { data: ReflectData }) {
  return (
    <Panel title="Coaching">
      <div className="space-y-2.5">
        <p className="text-[12.5px] leading-relaxed">
          <b className="font-semibold">{data.output.headline}</b>{" "}
          {data.output.summary_markdown}
        </p>
        <StyleChips data={data} />
        <Findings data={data} />
        {data.output.reflective_question && (
          <div className="rounded-md bg-secondary px-3 py-2 text-[12px] italic">
            {data.output.reflective_question}
          </div>
        )}
      </div>
    </Panel>
  );
}

// ---- main view ------------------------------------------------------------------

function fmtDay(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "short", month: "short", day: "numeric",
  });
}

export default function ReflectView() {
  const qc = useQueryClient();
  const [date, setDate] = useState<string | undefined>(undefined); // undefined = latest

  const { data, isLoading, error } = useQuery<ReflectData>({
    queryKey: ["reflect", date ?? "latest"],
    queryFn: () => api.reflect(date),
    retry: (count, err) => !(err instanceof NotFoundError) && count < 2,
  });

  const run = useMutation({
    mutationFn: () => api.runReflect(date),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reflect"] }),
  });

  const runButton = (
    <Button size="sm" className="h-7 text-[11px]" onClick={() => run.mutate()} disabled={run.isPending}>
      {run.isPending ? (
        <><Loader2 size={12} className="animate-spin" /> Reflecting…</>
      ) : (
        <><Play size={11} /> Run now</>
      )}
    </Button>
  );

  if (isLoading) {
    return (
      <div className="mx-auto max-w-[760px] space-y-2.5">
        <PanelSkeleton rows={4} /><PanelSkeleton rows={3} /><PanelSkeleton rows={4} />
      </div>
    );
  }

  if (error instanceof NotFoundError || !data) {
    return (
      <div className="mx-auto max-w-[720px]">
        <Panel title="Reflect" action={runButton}>
          <Empty>
            No reflection yet. It runs nightly at 23:45, or click Run now
            (metrics are computed locally; one Claude call interprets them).
            {run.isError && <span className="block pt-1 text-rose-600">{String(run.error)}</span>}
          </Empty>
        </Panel>
      </div>
    );
  }

  const dates = data.history.map((h) => h.date).sort();
  const cur = data.meta.date;
  const idx = dates.indexOf(cur);
  const prev = idx > 0 ? dates[idx - 1] : null;
  const next = idx >= 0 && idx < dates.length - 1 ? dates[idx + 1] : null;

  return (
    <div className="mx-auto max-w-[760px] space-y-2.5 pb-8">
      <div className="flex flex-wrap items-center gap-2 px-0.5">
        <h1 className="text-[15px] font-semibold tracking-tight">Reflect</h1>
        <div className="ml-1 flex items-center gap-0.5">
          <Button variant="outline" size="icon" className="h-6 w-6" disabled={!prev}
                  onClick={() => prev && setDate(prev)} aria-label="Previous reflection">
            <ChevronLeft size={13} />
          </Button>
          <span className="px-1.5 text-[12.5px] font-medium tabular-nums">{fmtDay(cur)}</span>
          <Button variant="outline" size="icon" className="h-6 w-6" disabled={!next}
                  onClick={() => next && setDate(next)} aria-label="Next reflection">
            <ChevronRight size={13} />
          </Button>
        </div>
        <span className="rounded-full bg-secondary px-2.5 py-0.5 text-[10.5px] text-muted-foreground">
          {data.meta.provider} · {data.meta.model}
        </span>
        <div className="grow" />
        {run.isError && <span className="text-[11px] text-rose-600">{String(run.error).slice(0, 80)}</span>}
        {runButton}
      </div>

      <HeroCard data={data} />
      <Optimize data={data} />
      <Coaching data={data} />
    </div>
  );
}

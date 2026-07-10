import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AutomationCandidate, type AutomationStatus, type BacklogEntry } from "../api";
import { Panel, PanelSkeleton, Empty } from "./shared";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ChevronLeft, ChevronRight, Zap, Clock, Wrench, ChevronDown, ChevronUp, Flame,
  Hammer, Check, X, Loader2, FileCode2,
} from "lucide-react";
import { cn } from "@/lib/utils";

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

const EFFORT_COLOR: Record<string, string> = {
  low: "bg-emerald-500/15 text-emerald-700 border-emerald-500/30",
  medium: "bg-amber-500/15 text-amber-700 border-amber-500/30",
  high: "bg-rose-500/15 text-rose-700 border-rose-500/30",
};

function CandidateCard({ c, daysSeen }: { c: AutomationCandidate; daysSeen?: number }) {
  const [expanded, setExpanded] = useState(false);
  const confPct = Math.round(c.confidence * 100);

  return (
    <div className="border border-border rounded-lg overflow-hidden">
      {/* Header row */}
      <div className="flex items-start gap-3 px-4 py-3">
        {/* Rank badge */}
        <div className="shrink-0 w-6 h-6 rounded-full bg-primary/10 text-primary flex items-center justify-center text-[11px] font-bold mt-0.5">
          {c.rank}
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[13px] font-semibold text-foreground">{c.workflow_name}</span>
            <Badge variant="outline" className={cn("text-[10px] px-1.5 py-0 border capitalize", EFFORT_COLOR[c.effort])}>
              {c.effort} effort
            </Badge>
            <span className="text-[10px] text-muted-foreground">{confPct}% confidence</span>
            {daysSeen != null && daysSeen >= 2 && (
              <Badge variant="outline" className="gap-1 text-[10px] px-1.5 py-0 border-orange-500/30 bg-orange-500/10 text-orange-700">
                <Flame size={9} />
                seen {daysSeen} days
              </Badge>
            )}
          </div>
          <p className="text-[12px] text-muted-foreground mt-0.5 leading-relaxed">{c.description}</p>
        </div>

        {/* Savings + expand */}
        <div className="shrink-0 flex flex-col items-end gap-1.5">
          {c.est_reclaimed_minutes_per_day > 0 && (
            <div className="flex items-center gap-1 text-[11px] font-semibold text-emerald-600 bg-emerald-500/10 px-2 py-0.5 rounded">
              <Clock size={10} />
              ~{Math.round(c.est_reclaimed_minutes_per_day)}m/day
            </div>
          )}
          <button
            onClick={() => setExpanded(v => !v)}
            className="text-[11px] text-muted-foreground hover:text-foreground flex items-center gap-0.5 transition-colors"
          >
            {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
            {expanded ? "less" : "details"}
          </button>
        </div>
      </div>

      {/* Meta strip */}
      <div className="px-4 pb-2.5 flex flex-wrap gap-2 -mt-1">
        {c.suggested_tool && (
          <div className="flex items-center gap-1 text-[10.5px] text-muted-foreground">
            <Wrench size={10} />
            {c.suggested_tool}
          </div>
        )}
        {c.evidence.apps.map(a => (
          <Badge key={a} variant="secondary" className="text-[10px] px-1.5 py-0 font-mono">
            {a}
          </Badge>
        ))}
      </div>

      {/* Expanded details */}
      {expanded && (
        <div className="border-t border-border bg-secondary/20 px-4 py-3 space-y-3">
          {c.evidence.observed_sequence.length > 0 && (
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground mb-1.5">
                Observed sequence
              </div>
              <ol className="space-y-0.5">
                {c.evidence.observed_sequence.map((step, i) => (
                  <li key={i} className="text-[11.5px] text-foreground flex gap-2">
                    <span className="text-muted-foreground shrink-0 tabular-nums">{i + 1}.</span>
                    {step}
                  </li>
                ))}
              </ol>
            </div>
          )}

          {c.evidence.sample_titles.length > 0 && (
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground mb-1.5">
                Window titles seen
              </div>
              <div className="flex flex-wrap gap-1">
                {c.evidence.sample_titles.map((t, i) => (
                  <span key={i} className="text-[10px] bg-card border border-border rounded px-1.5 py-0.5 text-muted-foreground truncate max-w-xs">
                    {t}
                  </span>
                ))}
              </div>
            </div>
          )}

          {c.suggested_script_sketch && (
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground mb-1.5">
                Script sketch
              </div>
              <pre className="text-[11px] bg-card border border-border rounded p-2.5 overflow-x-auto text-foreground whitespace-pre-wrap leading-relaxed">
                {c.suggested_script_sketch}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const STATUS_BADGE: Record<AutomationStatus, string> = {
  new: "bg-sky-500/10 text-sky-700 border-sky-500/30",
  accepted: "bg-amber-500/10 text-amber-700 border-amber-500/30",
  built: "bg-emerald-500/10 text-emerald-700 border-emerald-500/30",
  dismissed: "bg-muted text-muted-foreground border-border",
};

function BacklogRow({ entry }: { entry: BacklogEntry }) {
  const qc = useQueryClient();
  const [expanded, setExpanded] = useState(false);
  const invalidate = () => qc.invalidateQueries({ queryKey: ["automation"] });

  const setStatus = useMutation({
    mutationFn: (status: AutomationStatus) => api.setAutomationStatus(entry.workflow_key, status),
    onSuccess: invalidate,
  });
  const build = useMutation({
    mutationFn: () => api.buildAutomation(entry.workflow_key),
    onSuccess: invalidate,
  });

  return (
    <div className="border border-border rounded-lg">
      <div className="flex items-center gap-2.5 px-3 py-2">
        <Badge variant="outline" className={cn("text-[10px] px-1.5 py-0 border capitalize shrink-0", STATUS_BADGE[entry.status])}>
          {entry.status}
        </Badge>
        <button
          onClick={() => setExpanded((v) => !v)}
          className="flex-1 min-w-0 text-left flex items-center gap-2 group"
        >
          <span className="text-[12.5px] font-medium truncate group-hover:text-primary transition-colors">
            {entry.workflow_name}
          </span>
          {entry.days_seen >= 2 && (
            <Badge variant="outline" className="gap-1 text-[10px] px-1.5 py-0 border-orange-500/30 bg-orange-500/10 text-orange-700 shrink-0">
              <Flame size={9} />
              {entry.days_seen}d
            </Badge>
          )}
          {expanded ? <ChevronUp size={11} className="text-muted-foreground shrink-0" /> : <ChevronDown size={11} className="text-muted-foreground shrink-0" />}
        </button>

        <div className="flex items-center gap-1 shrink-0">
          {entry.status !== "built" && (
            <Button
              size="sm"
              variant="outline"
              className="h-6 text-[11px] gap-1 px-2"
              onClick={() => build.mutate()}
              disabled={build.isPending}
              title="Have Claude write the actual script (takes a minute or two)"
            >
              {build.isPending ? <Loader2 size={10} className="animate-spin" /> : <Hammer size={10} />}
              {build.isPending ? "Drafting…" : "Build it"}
            </Button>
          )}
          {entry.status === "new" && (
            <Button size="sm" variant="ghost" className="h-6 w-6 p-0" title="Accept"
              onClick={() => setStatus.mutate("accepted")}>
              <Check size={12} />
            </Button>
          )}
          {entry.status !== "dismissed" && (
            <Button size="sm" variant="ghost" className="h-6 w-6 p-0 text-muted-foreground" title="Dismiss"
              onClick={() => setStatus.mutate("dismissed")}>
              <X size={12} />
            </Button>
          )}
        </div>
      </div>

      {entry.built_path && (
        <div className="flex items-center gap-1.5 px-3 pb-2 -mt-0.5 text-[11px] text-emerald-700">
          <FileCode2 size={11} />
          <code className="truncate">{entry.built_path}</code>
        </div>
      )}
      {build.isError && (
        <div className="px-3 pb-2 -mt-0.5 text-[11px] text-destructive">
          Build failed — check backend logs.
        </div>
      )}

      {expanded && (
        <div className="border-t border-border bg-secondary/20 px-1 py-1">
          <CandidateCard c={entry.candidate} daysSeen={entry.days_seen} />
        </div>
      )}
    </div>
  );
}

export default function AutomationView() {
  const [date, setDate] = useState(todayISO());

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["automation", date],
    queryFn: () => api.automation(date),
  });

  const isNotFound = isError && error instanceof Error && error.message.startsWith("Not found:");

  return (
    <div className="flex flex-col gap-2.5">
      <div className="flex items-center justify-between mb-0.5">
        <h1 className="text-[13px] font-semibold text-muted-foreground uppercase tracking-wider">
          Automation
        </h1>
      </div>

      <Panel>
        {/* Date nav */}
        <div className="flex items-center gap-2 mb-3 -mt-0.5">
          <Button variant="ghost" size="icon" className="h-6 w-6" onClick={() => setDate(d => shiftDate(d, -1))}>
            <ChevronLeft size={13} />
          </Button>
          <span className="text-[13px] font-semibold text-foreground flex-1">{dayLabel(date)}</span>
          <Button
            variant="ghost"
            size="icon"
            className="h-6 w-6"
            onClick={() => setDate(d => shiftDate(d, 1))}
            disabled={date >= todayISO()}
          >
            <ChevronRight size={13} />
          </Button>
        </div>

        {isLoading && <PanelSkeleton rows={4} />}

        {isNotFound && (
          <Empty>
            No coaching run yet for {dayLabel(date)}. Run the coach first from the Feed view.
          </Empty>
        )}

        {isError && !isNotFound && (
          <Empty>Could not load automation candidates.</Empty>
        )}

        {data && data.candidates.length === 0 && (data.backlog ?? []).length === 0 && (
          <Empty>No automation candidates identified for this day.</Empty>
        )}

        {data && (data.backlog ?? []).length > 0 && (
          <div className="space-y-2 mb-4">
            <div className="flex items-center gap-2">
              <Flame size={13} className="text-orange-500" />
              <span className="text-[12px] font-semibold text-foreground">
                Backlog — persistent across days
              </span>
              <span className="text-[11px] text-muted-foreground">
                accept what's worth doing, dismiss noise, or have Claude build it
              </span>
            </div>
            {(data.backlog ?? []).map((entry) => (
              <BacklogRow key={entry.workflow_key} entry={entry} />
            ))}
          </div>
        )}

        {data && data.candidates.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-center gap-2 mb-3">
              <Zap size={13} className="text-primary" />
              <span className="text-[12px] text-muted-foreground">
                {data.candidates.length} workflow{data.candidates.length !== 1 ? "s" : ""} worth automating today
                {" · "}
                <span className="text-foreground font-medium">
                  ~{data.candidates.reduce((s, c) => s + c.est_reclaimed_minutes_per_day, 0).toFixed(0)}m/day
                </span>
                {" potential savings"}
              </span>
            </div>
            {data.candidates.map(c => (
              <CandidateCard key={c.rank} c={c} />
            ))}
          </div>
        )}
      </Panel>
    </div>
  );
}

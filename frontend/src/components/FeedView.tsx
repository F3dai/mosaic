import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, categoryColor, fmtDuration } from "../api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Dot, Empty, Panel, PanelSkeleton } from "./shared";
import { Loader2, Play, Pencil } from "lucide-react";

function dayLabel(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "numeric",
  });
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

function DayPanel() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["feed", "today"],
    queryFn: () => api.feed("today"),
  });

  if (isLoading) return <PanelSkeleton rows={6} />;
  if (isError || !data) return <Panel><Empty>Could not load activity.</Empty></Panel>;

  const hasActivity = data.total_minutes > 0;

  return (
    <Panel
      title={dayLabel(data.date)}
      action={
        <button
          className="p-1 rounded text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
          title="Edit (coming soon)"
        >
          <Pencil size={11} />
        </button>
      }
    >
      {data.narrative && (
        <div className="mb-3">
          <p className="text-[13px] font-semibold text-foreground mb-0.5">
            {data.narrative.headline}
          </p>
          <p className="text-[12.5px] text-muted-foreground leading-relaxed">
            {data.narrative.narrative_markdown}
          </p>
        </div>
      )}

      {!hasActivity ? (
        <Empty>No activity yet for today.</Empty>
      ) : (
        <>
          {/* Category chips */}
          {data.categories.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mb-3">
              {data.categories.map((c) => (
                <Badge
                  key={c.name}
                  variant="secondary"
                  className="gap-1.5 text-[11.5px] font-medium py-0.5 px-2"
                >
                  <Dot color={categoryColor(c.name)} />
                  {c.name}: {c.hours}h
                </Badge>
              ))}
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
        </>
      )}
    </Panel>
  );
}

export default function FeedView() {
  const qc = useQueryClient();
  const [errorMsg, setErrorMsg] = useState("");

  const coach = useMutation({
    mutationFn: () => api.runCoach("today"),
    onMutate: () => setErrorMsg(""),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["feed"] });
      qc.invalidateQueries({ queryKey: ["goals"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: () => setErrorMsg("Coach run failed — check backend logs"),
  });

  return (
    <div className="flex flex-col gap-2.5">
      {/* View header */}
      <div className="flex items-center justify-between mb-0.5">
        <h1 className="text-[13px] font-semibold text-muted-foreground uppercase tracking-wider">
          Feed
        </h1>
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
            {coach.isPending ? "Running…" : "Run coach"}
          </Button>
        </div>
      </div>

      {/* Two-column layout: goals sidebar + day panel */}
      <div className="grid grid-cols-[240px_1fr] gap-2.5 items-start">
        <GoalsPanel />
        <DayPanel />
      </div>
    </div>
  );
}

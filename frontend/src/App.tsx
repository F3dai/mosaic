import { useState } from "react";
import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { api, NotFoundError } from "./api";
import { dateInWords, shiftISO, todayISO } from "./util";
import Ribbon from "./components/Ribbon";
import Summary from "./components/Summary";
import Breakdown from "./components/Breakdown";
import Projects from "./components/Projects";
import Automation from "./components/Automation";
import EmptyState from "./components/EmptyState";

// The backend keys its seeded data on "today"; mirror that while letting the
// user page through nearby dates for the live view.
function apiDateParam(date: string): string {
  return date === todayISO() ? "today" : date;
}

export default function App() {
  const qc = useQueryClient();
  const [date, setDate] = useState<string>(todayISO());
  const apiDate = apiDateParam(date);

  const health = useQuery({
    queryKey: ["health"],
    queryFn: api.health,
    refetchInterval: 30000,
  });

  const timeline = useQuery({
    queryKey: ["timeline", date],
    queryFn: () => api.timeline(apiDate),
  });

  const breakdown = useQuery({
    queryKey: ["breakdown", date],
    queryFn: () => api.breakdown(apiDate, "category"),
  });

  const summary = useQuery({
    queryKey: ["summary", date],
    queryFn: () => api.summary(apiDate),
    retry: (count, err) => !(err instanceof NotFoundError) && count < 2,
  });

  const automation = useQuery({
    queryKey: ["automation", date],
    queryFn: () => api.automation(apiDate),
    retry: (count, err) => !(err instanceof NotFoundError) && count < 2,
  });

  const coach = useMutation({
    mutationFn: () => api.runCoach(apiDate),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["summary", date] });
      qc.invalidateQueries({ queryKey: ["automation", date] });
      qc.invalidateQueries({ queryKey: ["timeline", date] });
      qc.invalidateQueries({ queryKey: ["breakdown", date] });
    },
  });

  const summaryMissing = summary.error instanceof NotFoundError;
  const automationMissing = automation.error instanceof NotFoundError;
  const focusScore = summary.data?.narrative.focus_score;
  const totalActive = summary.data?.narrative.total_active_minutes;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="wordmark">Mosaic</span>
        </div>

        <div className="date-control">
          <button
            className="icon-btn"
            aria-label="Previous day"
            onClick={() => setDate((d) => shiftISO(d, -1))}
          >
            ‹
          </button>
          <button
            className="btn btn-ghost today-btn"
            onClick={() => setDate(todayISO())}
            title={dateInWords(date)}
          >
            {date === todayISO() ? "Today" : dateInWords(date)}
          </button>
          <button
            className="icon-btn"
            aria-label="Next day"
            onClick={() => setDate((d) => shiftISO(d, 1))}
          >
            ›
          </button>
        </div>

        <div className="topbar-right">
          <div
            className="health"
            title={
              health.data
                ? `ActivityWatch ${health.data.aw} · ${health.data.provider} / ${health.data.model}`
                : "checking…"
            }
          >
            <span
              className={`health-dot ${
                health.data?.aw === "up" ? "up" : "down"
              }`}
            />
            <span className="health-label mono">
              {health.data?.provider ?? "…"}
            </span>
          </div>
          <button
            className="btn btn-primary"
            onClick={() => coach.mutate()}
            disabled={coach.isPending}
          >
            {coach.isPending ? "Running coach…" : "Run coach"}
          </button>
        </div>
      </header>

      <main className="content">
        {/* Hero ribbon */}
        <section className="hero card">
          {timeline.isLoading ? (
            <div className="skeleton ribbon-skeleton" />
          ) : timeline.data ? (
            <Ribbon
              timeline={timeline.data}
              focusScore={focusScore}
              totalActiveMinutes={totalActive}
            />
          ) : (
            <p className="muted-text">Could not load the timeline.</p>
          )}
        </section>

        {/* Summary + breakdown */}
        <div className="two-col">
          <div className="col-left">
            {summaryMissing ? (
              <EmptyState
                title="Your day, rebuilt"
                message="No coaching run exists for this day yet. Run the coach to rebuild it from your activity."
                onRun={() => coach.mutate()}
                running={coach.isPending}
              />
            ) : summary.isLoading ? (
              <div className="card skeleton-card" />
            ) : summary.data ? (
              <Summary date={apiDate} narrative={summary.data.narrative} />
            ) : (
              <p className="muted-text">Could not load the summary.</p>
            )}
          </div>

          <div className="col-right">
            {breakdown.isLoading ? (
              <div className="card skeleton-card" />
            ) : breakdown.data ? (
              <Breakdown breakdown={breakdown.data} />
            ) : (
              <p className="muted-text">Could not load the breakdown.</p>
            )}
          </div>
        </div>

        {/* Projects */}
        {summary.data && <Projects projects={summary.data.projects} />}

        {/* Automation */}
        {automationMissing ? (
          <EmptyState
            title="Worth automating"
            message="No automation suggestions yet. Run the coach to surface repeatable workflows."
            onRun={() => coach.mutate()}
            running={coach.isPending}
          />
        ) : (
          automation.data && <Automation automation={automation.data} />
        )}

        <footer className="foot mono">
          Mosaic · local-first activity dashboard
        </footer>
      </main>
    </div>
  );
}

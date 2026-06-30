import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, categoryColor, fmtDuration } from "../api";
import { Card, CardSkeleton, CategoryChip, Dot, Empty } from "./ui";

const REACTIONS = ["👀", "💪", "🚀", "❤️", "🙏"];

function dayLabel(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  });
}

function GoalsCard() {
  const { data, isLoading } = useQuery({ queryKey: ["goals"], queryFn: api.goals });
  if (isLoading || !data) return <CardSkeleton lines={2} />;

  const today = data.today_hours;
  const target = data.target_hours;
  const totalPct = Math.min(100, (data.total_hours / target) * 100);
  const todayPct = Math.min(100, (today / target) * 100);

  return (
    <Card>
      <div className="card-head">
        <span className="card-title">Goals</span>
        <span className="card-sub">({today}h today)</span>
      </div>
      <div className="check-row">
        <span className="check-box">✓</span>
        <span className="check-label">Ship Phase 1</span>
      </div>
      <div className="progress-block">
        <div className="progress-meta">
          <span>Total Time</span>
          <span>
            <strong>{today}h</strong> / {target}h / week
          </span>
        </div>
        <div className="progress-track" role="progressbar" aria-valuenow={Math.round(today)} aria-valuemax={Math.round(target)}>
          <div className="progress-fill" style={{ width: `${totalPct}%` }} />
          <div className="progress-today" style={{ width: `${todayPct}%` }} />
        </div>
      </div>
    </Card>
  );
}

function DayCard() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["feed", "today"],
    queryFn: () => api.feed("today"),
  });

  if (isLoading) return <CardSkeleton lines={6} />;
  if (isError || !data) return <Card><Empty>Could not load activity.</Empty></Card>;

  const hasActivity = data.total_minutes > 0;

  return (
    <Card>
      <div className="card-head">
        <span className="card-title">{dayLabel(data.date)}</span>
        <span className="spacer" />
        <button className="icon-btn" title="Edit (coming soon)" aria-label="Edit day">
          ✏️
        </button>
      </div>

      {data.narrative && (
        <>
          <div className="narrative-head">{data.narrative.headline}</div>
          <p className="narrative-body">{data.narrative.narrative_markdown}</p>
        </>
      )}

      {!hasActivity ? (
        <Empty>No activity yet for today.</Empty>
      ) : (
        <>
          {data.categories.length > 0 && (
            <div className="chip-row" style={{ marginBottom: 12 }}>
              {data.categories.map((c) => (
                <CategoryChip key={c.name} name={c.name} label={`${c.name}: ${c.hours}h`} />
              ))}
            </div>
          )}

          {data.stats.length > 0 && (
            <div className="chip-row" style={{ marginBottom: 18 }}>
              {data.stats.map((s) => (
                <span className="chip" key={s.label}>
                  {s.label}: {s.hours}h
                </span>
              ))}
            </div>
          )}

          {data.tasks.length > 0 && (
            <div className="task-list">
              {data.tasks.map((t, i) => (
                <div className="task-row" key={`${t.title}-${i}`}>
                  <Dot color={categoryColor(t.category)} />
                  <span className="task-title">
                    {t.title}
                    {t.project && <span className="task-proj"> · {t.project}</span>}
                  </span>
                  <span className="pill">{fmtDuration(t.minutes)}</span>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      <div className="feed-foot">
        {REACTIONS.map((r) => (
          <button className="reaction" key={r} type="button" aria-label={`React ${r}`}>
            {r}
          </button>
        ))}
        <span className="spacer" />
        <button className="btn" type="button">
          Comment
        </button>
      </div>
    </Card>
  );
}

export default function FeedView() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<string>("");

  const coach = useMutation({
    mutationFn: () => api.runCoach("today"),
    onMutate: () => setStatus("Running coach…"),
    onSuccess: () => {
      setStatus("");
      qc.invalidateQueries({ queryKey: ["feed"] });
      qc.invalidateQueries({ queryKey: ["goals"] });
      qc.invalidateQueries({ queryKey: ["stats"] });
    },
    onError: () => setStatus("Coach run failed"),
  });

  return (
    <>
      <div className="view-head">
        <h1 className="page-title">Feed</h1>
        <button
          className="btn btn-accent"
          onClick={() => coach.mutate()}
          disabled={coach.isPending}
        >
          {coach.isPending ? <span className="spin">↻</span> : "✨"}{" "}
          {coach.isPending ? "Running…" : "Run coach"}
        </button>
      </div>
      {status && !coach.isPending && (
        <div className="card-sub" style={{ marginBottom: 12 }}>{status}</div>
      )}
      <div className="col">
        <GoalsCard />
        <DayCard />
      </div>
    </>
  );
}

import { useQuery } from "@tanstack/react-query";
import { api, categoryColor } from "../api";
import { Card, CardSkeleton, Dot, Empty } from "./ui";
import DayBarChart from "./DayBarChart";
import Heatmap from "./Heatmap";

export default function StatsView() {
  const stats = useQuery({ queryKey: ["stats", 7], queryFn: () => api.stats(7) });
  const heatmap = useQuery({ queryKey: ["heatmap", 182], queryFn: () => api.heatmap(182) });

  return (
    <>
      <div className="view-head">
        <h1 className="page-title">Stats</h1>
      </div>

      <div className="two-col">
        {/* Left column */}
        <div className="col">
          {stats.isLoading ? (
            <CardSkeleton lines={5} />
          ) : stats.isError || !stats.data ? (
            <Card><Empty>Could not load stats.</Empty></Card>
          ) : (
            <Card>
              <div className="card-head">
                <span className="big-stat">{stats.data.avg_per_workday_hours}h</span>
                <span className="card-sub">avg/workday</span>
              </div>
              {stats.data.days.length === 0 ? (
                <Empty>No activity yet.</Empty>
              ) : (
                <DayBarChart bars={stats.data.days} />
              )}
            </Card>
          )}

          <Card>
            <div className="card-head">
              <span className="card-title">Activity Calendar</span>
            </div>
            {heatmap.isLoading ? (
              <CardSkeleton lines={3} />
            ) : heatmap.isError || !heatmap.data ? (
              <Empty>Could not load heatmap.</Empty>
            ) : (
              <Heatmap days={heatmap.data.days} />
            )}
          </Card>
        </div>

        {/* Right column */}
        <div className="col">
          {stats.isLoading ? (
            <CardSkeleton lines={5} />
          ) : stats.data ? (
            <Card>
              <div className="card-head">
                <span className="big-stat">{stats.data.total_hours}h</span>
                <span className="card-sub">last 7 days</span>
              </div>
              {stats.data.category_totals.length === 0 ? (
                <Empty>No activity yet.</Empty>
              ) : (
                stats.data.category_totals.map((c) => (
                  <div className="cat-bar-row" key={c.name}>
                    <span className="cat-bar-label">
                      <Dot color={categoryColor(c.name)} />
                      {c.name}
                    </span>
                    <span className="cat-bar-val">{c.hours}h</span>
                    <div className="cat-bar-track">
                      <div
                        className="cat-bar-fill"
                        style={{ width: `${c.pct}%`, background: categoryColor(c.name) }}
                      />
                    </div>
                  </div>
                ))
              )}
            </Card>
          ) : null}
        </div>
      </div>
    </>
  );
}

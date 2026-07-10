import { useQuery } from "@tanstack/react-query";
import { api, categoryColor } from "../api";
import { Dot, Empty, Panel, PanelSkeleton } from "./shared";
import DayBarChart from "./DayBarChart";
import Heatmap from "./Heatmap";
import TrendsSection from "./TrendsSection";

function KpiCard({ value, label }: { value: string; label: string }) {
  return (
    <Panel>
      <div className="flex flex-col gap-0.5">
        <span className="text-[22px] font-bold tracking-tight text-foreground leading-none">
          {value}
        </span>
        <span className="text-[11px] text-muted-foreground">{label}</span>
      </div>
    </Panel>
  );
}

export default function StatsView() {
  const stats = useQuery({ queryKey: ["stats", 7], queryFn: () => api.stats(7) });
  const heatmap = useQuery({ queryKey: ["heatmap", 182], queryFn: () => api.heatmap(182) });

  const topCategory = stats.data?.category_totals[0];

  return (
    <div className="flex flex-col gap-2.5">
      <div className="mb-0.5">
        <h1 className="text-[13px] font-semibold text-muted-foreground uppercase tracking-wider">
          Stats
        </h1>
      </div>

      {/* KPI row */}
      {stats.isLoading ? (
        <div className="grid grid-cols-4 gap-2.5">
          {[0,1,2,3].map(i => <PanelSkeleton key={i} rows={2} />)}
        </div>
      ) : stats.data ? (
        <div className="grid grid-cols-4 gap-2.5">
          <KpiCard value={`${stats.data.total_hours}h`} label="Last 7 days" />
          <KpiCard value={`${stats.data.avg_per_workday_hours}h`} label="Avg per workday" />
          <KpiCard
            value={`${stats.data.days.filter(d => d.total_minutes > 0).length}d`}
            label="Active days"
          />
          <KpiCard
            value={topCategory?.name ?? "—"}
            label={topCategory ? `${topCategory.pct}% of time` : "Top category"}
          />
        </div>
      ) : null}

      {/* Trends over 30 days */}
      <TrendsSection />

      {/* Charts row */}
      <div className="grid grid-cols-[3fr_2fr] gap-2.5 items-start">
        {/* Day bars */}
        {stats.isLoading ? (
          <PanelSkeleton rows={5} />
        ) : stats.isError || !stats.data ? (
          <Panel><Empty>Could not load stats.</Empty></Panel>
        ) : (
          <Panel title="Daily breakdown — last 7 days">
            {stats.data.days.length === 0 ? (
              <Empty>No activity yet.</Empty>
            ) : (
              <DayBarChart bars={stats.data.days} height={185} />
            )}
          </Panel>
        )}

        {/* Category totals */}
        {stats.data ? (
          <Panel title="By category">
            {stats.data.category_totals.length === 0 ? (
              <Empty>No activity yet.</Empty>
            ) : (
              <div className="flex flex-col gap-2.5">
                {stats.data.category_totals.map((c) => (
                  <div key={c.name} className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="flex items-center gap-1.5 text-[12.5px] font-medium">
                        <Dot color={categoryColor(c.name)} />
                        {c.name}
                      </span>
                      <span className="text-[12px] font-semibold tabular-nums">{c.hours}h</span>
                    </div>
                    <div className="h-1.5 rounded-full overflow-hidden bg-secondary">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${c.pct}%`, background: categoryColor(c.name) }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        ) : null}
      </div>

      {/* Heatmap */}
      <Panel title="Activity calendar — last 6 months">
        {heatmap.isLoading ? (
          <PanelSkeleton rows={3} />
        ) : heatmap.isError || !heatmap.data ? (
          <Empty>Could not load heatmap.</Empty>
        ) : (
          <Heatmap days={heatmap.data.days} />
        )}
      </Panel>
    </div>
  );
}

import { useQuery } from "@tanstack/react-query";
import {
  Line, LineChart, CartesianGrid, ResponsiveContainer, XAxis, YAxis, Tooltip,
} from "recharts";
import { api, categoryColor, type TrendDay } from "../api";
import { Empty, Panel, PanelSkeleton } from "./shared";
import { Flame, Clock, TrendingUp, CalendarCheck } from "lucide-react";

function fmtClock(min: number | null): string {
  if (min == null) return "—";
  const h24 = Math.floor(min / 60);
  const m = min % 60;
  const ampm = h24 >= 12 ? "PM" : "AM";
  const h12 = h24 % 12 === 0 ? 12 : h24 % 12;
  return `${h12}:${String(m).padStart(2, "0")} ${ampm}`;
}

function shortDate(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", { month: "numeric", day: "numeric" });
}

function TrendKpi({ Icon, value, label }: { Icon: typeof Flame; value: string; label: string }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="w-7 h-7 rounded-md bg-secondary grid place-items-center shrink-0">
        <Icon size={13} className="text-muted-foreground" />
      </div>
      <div className="flex flex-col">
        <span className="text-[15px] font-bold leading-none text-foreground">{value}</span>
        <span className="text-[10.5px] text-muted-foreground mt-0.5">{label}</span>
      </div>
    </div>
  );
}

export default function TrendsSection() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["trends", 30],
    queryFn: () => api.trends(30),
  });

  if (isLoading) return <PanelSkeleton rows={5} />;
  if (isError || !data) return <Panel title="Trends"><Empty>Could not load trends.</Empty></Panel>;

  const s = data.summary;
  const rows = data.days.map((d: TrendDay) => ({
    date: shortDate(d.date),
    hours: +(d.total_minutes / 60).toFixed(2),
    start: d.first_activity_min,
  }));

  return (
    <div className="flex flex-col gap-2.5">
      {/* Summary KPIs */}
      <Panel title="Trends — last 30 days">
        <div className="grid grid-cols-4 gap-3">
          <TrendKpi Icon={Clock} value={fmtClock(s.avg_start_min)} label="Avg start time" />
          <TrendKpi Icon={TrendingUp} value={`${(s.avg_total_minutes / 60).toFixed(1)}h`} label="Avg active / day" />
          <TrendKpi Icon={CalendarCheck} value={`${s.active_days}d`} label="Active days" />
          <TrendKpi Icon={Flame} value={`${s.deep_work_streak}d`} label="Deep-work streak" />
        </div>
      </Panel>

      {/* Two line charts: active hours + start time */}
      <div className="grid grid-cols-2 gap-2.5 items-start">
        <Panel title="Active hours">
          <ResponsiveContainer width="100%" height={170}>
            <LineChart data={rows} margin={{ top: 8, right: 10, left: 4, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis dataKey="date" tickLine={false} axisLine={false} tick={{ fontSize: 9.5 }}
                interval={Math.ceil(rows.length / 8)} />
              <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 9.5 }} width={48}
                tickFormatter={(v: number) => `${v}h`} />
              <Tooltip
                contentStyle={{ fontSize: 11, borderRadius: 6, border: "1px solid var(--border)" }}
                formatter={(v: number) => [`${v}h`, "active"]}
              />
              <Line type="monotone" dataKey="hours" stroke="var(--primary)" strokeWidth={2}
                dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </Panel>

        <Panel title="When you start work">
          <ResponsiveContainer width="100%" height={170}>
            <LineChart data={rows} margin={{ top: 8, right: 10, left: 4, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis dataKey="date" tickLine={false} axisLine={false} tick={{ fontSize: 9.5 }}
                interval={Math.ceil(rows.length / 8)} />
              <YAxis tickLine={false} axisLine={false} tick={{ fontSize: 9.5 }} width={48}
                domain={[6 * 60, 14 * 60]} reversed
                tickFormatter={(v: number) => fmtClock(v).replace(":00", "")} />
              <Tooltip
                contentStyle={{ fontSize: 11, borderRadius: 6, border: "1px solid var(--border)" }}
                formatter={(v: number) => [fmtClock(v), "started"]}
              />
              <Line type="monotone" dataKey="start" stroke={categoryColor("Coding")} strokeWidth={2}
                dot={{ r: 2 }} connectNulls isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </Panel>
      </div>
    </div>
  );
}

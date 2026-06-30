import { Cell, Pie, PieChart, ResponsiveContainer } from "recharts";
import type { Breakdown as BreakdownData } from "../api";
import { categoryColor } from "../api";

interface Props {
  breakdown: BreakdownData;
}

export default function Breakdown({ breakdown }: Props) {
  const items = breakdown.items;
  const total = Math.round(breakdown.total_minutes);

  return (
    <section className="card breakdown-card">
      <div className="card-head">
        <h2 className="section-title">Where the time went</h2>
      </div>

      {items.length === 0 ? (
        <p className="muted-text">No category data for this day.</p>
      ) : (
        <div className="breakdown-body">
          <div className="donut-wrap" aria-hidden="true">
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie
                  data={items}
                  dataKey="minutes"
                  nameKey="name"
                  innerRadius={58}
                  outerRadius={88}
                  paddingAngle={2}
                  stroke="none"
                  isAnimationActive={false}
                >
                  {items.map((it) => (
                    <Cell key={it.name} fill={categoryColor(it.name)} />
                  ))}
                </Pie>
              </PieChart>
            </ResponsiveContainer>
            <div className="donut-center">
              <span className="donut-total mono">{total}</span>
              <span className="donut-unit">min</span>
            </div>
          </div>

          <ul className="legend">
            {items.map((it) => (
              <li key={it.name} className="legend-row">
                <span
                  className="legend-dot"
                  style={{ background: categoryColor(it.name) }}
                />
                <span className="legend-name">{it.name}</span>
                <span className="legend-val mono">
                  {Math.round(it.minutes)}m · {it.pct.toFixed(0)}%
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

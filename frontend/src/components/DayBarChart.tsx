import {
  Bar, BarChart, CartesianGrid, LabelList,
  ResponsiveContainer, XAxis, YAxis,
} from "recharts";
import { categoryColor, type DayBar } from "../api";

interface Row {
  weekday: string;
  total: number;
  [cat: string]: number | string;
}

export default function DayBarChart({ bars, height = 200 }: { bars: DayBar[]; height?: number }) {
  const cats: string[] = [];
  bars.forEach((b) =>
    b.segments.forEach((s) => { if (!cats.includes(s.category)) cats.push(s.category); })
  );

  const data: Row[] = bars.map((b) => {
    const row: Row = { weekday: b.weekday, total: +(b.total_minutes / 60).toFixed(1) };
    cats.forEach((c) => (row[c] = 0));
    b.segments.forEach((s) => {
      row[s.category] = +(((row[s.category] as number) || 0) + s.minutes / 60).toFixed(2);
    });
    return row;
  });

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 20, right: 4, left: 4, bottom: 0 }} barCategoryGap="30%">
        <CartesianGrid vertical={false} stroke="var(--border)" />
        <XAxis dataKey="weekday" tickLine={false} axisLine={false} tick={{ fontSize: 10.5 }} />
        <YAxis hide domain={[0, "dataMax"]} />
        {cats.map((c, i) => (
          <Bar
            key={c}
            dataKey={c}
            stackId="a"
            fill={categoryColor(c)}
            radius={i === cats.length - 1 ? [3, 3, 0, 0] : [0, 0, 0, 0]}
            isAnimationActive={false}
          >
            {i === cats.length - 1 && (
              <LabelList
                dataKey="total"
                position="top"
                className="bar-total-label"
                formatter={(v: number) => (v > 0 ? `${v}h` : "")}
              />
            )}
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

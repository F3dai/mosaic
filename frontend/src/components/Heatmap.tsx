import { type HeatmapDay } from "../api";

const RAMP = ["#F3D9EA", "#E18FC0", "#C2569A", "#9B2F77"];

function heatColor(minutes: number): string {
  if (minutes <= 0) return "var(--chip)";
  if (minutes < 90) return RAMP[0];
  if (minutes < 180) return RAMP[1];
  if (minutes < 300) return RAMP[2];
  return RAMP[3];
}

interface Cell {
  date: string;
  minutes: number;
}

export default function Heatmap({ days }: { days: HeatmapDay[] }) {
  if (days.length === 0) return null;

  // Pad the front so the first cell aligns to Monday (row 0).
  const first = new Date(days[0].date + "T00:00:00");
  const lead = (first.getDay() + 6) % 7; // Mon=0 .. Sun=6
  const cells: (Cell | null)[] = [];
  for (let i = 0; i < lead; i++) cells.push(null);
  days.forEach((d) => cells.push({ date: d.date, minutes: d.minutes }));

  const columns: (Cell | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) {
    columns.push(cells.slice(i, i + 7));
  }

  // Month labels: show month abbrev at first column whose Monday begins a new month.
  let lastLabelCol = -10;
  const monthLabels = columns.map((col, ci) => {
    const ref = col.find((c) => c)?.date;
    if (!ref) return "";
    const m = new Date(ref + "T00:00:00").getMonth();
    const prevRef = ci > 0 ? columns[ci - 1].find((c) => c)?.date : undefined;
    const prevM = prevRef ? new Date(prevRef + "T00:00:00").getMonth() : -1;
    if (m !== prevM && ci - lastLabelCol >= 3) {
      lastLabelCol = ci;
      return new Date(ref + "T00:00:00").toLocaleDateString("en-US", { month: "short" });
    }
    return "";
  });

  return (
    <div className="heatmap-scroll">
      <div className="heat-months">
        {monthLabels.map((m, i) => (
          <span key={i} style={{ width: 11, flex: "none" }}>
            {m}
          </span>
        ))}
      </div>
      <div className="heatmap">
        {columns.map((col, ci) => (
          <div className="heat-col" key={ci}>
            {col.map((cell, ri) => (
              <div
                className="heat-cell"
                key={ri}
                style={{ background: cell ? heatColor(cell.minutes) : "transparent" }}
                title={cell ? `${cell.date}: ${Math.round(cell.minutes)} min` : ""}
              />
            ))}
          </div>
        ))}
      </div>
      <div className="heat-legend">
        <span>Less</span>
        <span className="heat-cell" style={{ background: "var(--chip)" }} />
        {RAMP.map((c) => (
          <span key={c} className="heat-cell" style={{ background: c }} />
        ))}
        <span>More</span>
      </div>
    </div>
  );
}

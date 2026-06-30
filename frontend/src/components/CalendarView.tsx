import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, categoryColor, categoryShade, categoryTint } from "../api";
import { Card, CardSkeleton, Dot, Empty } from "./ui";

const HOUR_PX = 44;
const START_HOUR = 7;
const END_HOUR = 19;
const HOURS = Array.from({ length: END_HOUR - START_HOUR + 1 }, (_, i) => START_HOUR + i);

function fmtHour(h: number): string {
  if (h === 12) return "12PM";
  if (h === 0) return "12AM";
  return h > 12 ? `${h - 12}PM` : `${h}AM`;
}

function monthLabel(weekStart: string): string {
  const d = new Date(weekStart + "T00:00:00");
  return d.toLocaleDateString("en-US", { month: "long", year: "numeric" });
}

function shiftDate(iso: string, deltaDays: number): string {
  const d = new Date(iso + "T00:00:00");
  d.setDate(d.getDate() + deltaDays);
  return d.toISOString().slice(0, 10);
}

export default function CalendarView() {
  const [date, setDate] = useState<string>("today");
  const { data, isLoading, isError } = useQuery({
    queryKey: ["calendar", date],
    queryFn: () => api.calendar(date),
  });

  const present = new Set<string>();
  data?.days.forEach((d) => d.blocks.forEach((b) => present.add(b.category)));

  return (
    <>
      <div className="view-head">
        <h1 className="page-title">Calendar</h1>
      </div>

      {isLoading && <CardSkeleton lines={8} />}
      {isError && (
        <Card>
          <Empty>Could not load calendar.</Empty>
        </Card>
      )}

      {data && (
        <Card>
          <div className="cal-head">
            <span className="card-title">{monthLabel(data.week_start)}</span>
            <div className="toggle-group">
              <button type="button">Day</button>
              <button type="button" className="active">
                Week
              </button>
              <button type="button">Month</button>
            </div>
            <button
              className="icon-btn"
              aria-label="Previous week"
              onClick={() => setDate(shiftDate(data.week_start, -7))}
            >
              ‹
            </button>
            <button
              className="icon-btn"
              aria-label="Next week"
              onClick={() => setDate(shiftDate(data.week_start, 7))}
            >
              ›
            </button>
            <span className="spacer" />
            <div className="legend">
              {[...present].map((c) => (
                <span className="legend-item" key={c}>
                  <Dot color={categoryColor(c)} />
                  {c}
                </span>
              ))}
            </div>
          </div>

          <div className="cal-grid">
            <div className="cal-corner" />
            {data.days.map((d) => (
              <div className="cal-col-head" key={d.date}>
                <div className="wd">{d.weekday}</div>
                <div className="dn">{d.day}</div>
              </div>
            ))}

            <div className="cal-body">
              <div
                className="cal-gutter"
                style={{ height: HOURS.length * HOUR_PX }}
              >
                {HOURS.map((h, i) => (
                  <div
                    className="cal-hour"
                    key={h}
                    style={{ top: i * HOUR_PX }}
                  >
                    {fmtHour(h)}
                  </div>
                ))}
              </div>

              {data.days.map((d) => (
                <div
                  className="cal-day"
                  key={d.date}
                  style={{
                    height: HOURS.length * HOUR_PX,
                    backgroundSize: `100% ${HOUR_PX}px`,
                  }}
                >
                  {d.blocks.map((b, i) => {
                    const s = new Date(b.start);
                    const startHour = s.getHours() + s.getMinutes() / 60;
                    const top = (startHour - START_HOUR) * HOUR_PX;
                    const height = Math.max(18, (b.minutes / 60) * HOUR_PX);
                    if (top < -height) return null;
                    return (
                      <div
                        className="cal-block"
                        key={i}
                        style={{
                          top,
                          height,
                          background: categoryTint(b.category),
                          color: categoryShade(b.category),
                        }}
                        title={`${b.title} · ${b.app}`}
                      >
                        <span
                          className="bar"
                          style={{ background: categoryColor(b.category) }}
                        />
                        <div className="bt">{b.title}</div>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </Card>
      )}
    </>
  );
}

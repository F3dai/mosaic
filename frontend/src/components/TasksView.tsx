import { useQuery } from "@tanstack/react-query";
import { api, categoryColor, fmtDuration } from "../api";
import { Card, CardSkeleton, Dot, Empty } from "./ui";
import DayBarChart from "./DayBarChart";

function fmtShortDate(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export default function TasksView() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["tasks", 7],
    queryFn: () => api.tasks(7),
  });

  const rows = (data?.tasks ?? [])
    .slice()
    .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0))
    .slice(0, 40);

  return (
    <>
      <div className="view-head">
        <h1 className="page-title">Tasks</h1>
      </div>

      {isLoading && (
        <div className="col">
          <CardSkeleton lines={5} />
          <CardSkeleton lines={6} />
        </div>
      )}
      {isError && (
        <Card>
          <Empty>Could not load tasks.</Empty>
        </Card>
      )}

      {data && (
        <div className="col">
          <Card>
            <div className="card-head">
              <span className="card-title">Last 7 days</span>
            </div>
            {data.bars.length === 0 ? (
              <Empty>No activity yet.</Empty>
            ) : (
              <DayBarChart bars={data.bars} />
            )}
          </Card>

          <Card>
            {rows.length === 0 ? (
              <Empty>No tasks recorded.</Empty>
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>Project</th>
                    <th>Date</th>
                    <th className="right">Duration</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((t, i) => (
                    <tr key={`${t.title}-${t.date}-${i}`}>
                      <td className="cell-title">{t.title}</td>
                      <td>
                        <span className="cell-proj">
                          <Dot color={categoryColor(t.category)} />
                          {t.project || t.category}
                        </span>
                      </td>
                      <td className="cell-date">{fmtShortDate(t.date)}</td>
                      <td className="right">
                        <span className="pill">{fmtDuration(t.minutes)}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      )}
    </>
  );
}

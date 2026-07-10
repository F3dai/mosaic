import { useQuery } from "@tanstack/react-query";
import { type Layout } from "react-grid-layout";
import { api, categoryColor, fmtDuration } from "../api";
import { Dot, Empty, Panel, PanelSkeleton } from "./shared";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import DayBarChart from "./DayBarChart";
import DashboardGrid from "./DashboardGrid";

const TASKS_LAYOUT: Layout[] = [
  { i: "bars", x: 0, y: 0, w: 4, h: 26, minW: 2, minH: 10 },
  { i: "table", x: 4, y: 0, w: 8, h: 60, minW: 3, minH: 12 },
];

function fmtShortDate(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    month: "short", day: "numeric",
  });
}

export default function TasksView() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["tasks", 7],
    queryFn: () => api.tasks(7),
  });

  const rows = (data?.tasks ?? [])
    .slice()
    .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0))
    .slice(0, 50);

  return (
    <div className="flex flex-col gap-2.5">
      <div className="mb-0.5">
        <h1 className="text-[13px] font-semibold text-muted-foreground uppercase tracking-wider">
          Tasks
        </h1>
      </div>

      {isLoading && (
        <div className="flex flex-col gap-2.5">
          <PanelSkeleton rows={5} />
          <PanelSkeleton rows={6} />
        </div>
      )}
      {isError && <Panel><Empty>Could not load tasks.</Empty></Panel>}

      {data && (
        <DashboardGrid
          storageKey="mosaic.tasks.layout.v1"
          defaultLayout={TASKS_LAYOUT}
          panels={[
            {
              id: "bars",
              node: (
                <Panel title="Last 7 days" fill>
                  {data.bars.length === 0 ? (
                    <Empty>No activity yet.</Empty>
                  ) : (
                    <DayBarChart bars={data.bars} height={190} />
                  )}
                </Panel>
              ),
            },
            {
              id: "table",
              node: (
          <Panel title="Recorded tasks" fill noPad>
            {rows.length === 0 ? (
              <div className="px-3 py-2.5">
                <Empty>No tasks recorded.</Empty>
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent border-border">
                    <TableHead className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground py-1.5 h-auto">
                      Title
                    </TableHead>
                    <TableHead className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground py-1.5 h-auto">
                      Project
                    </TableHead>
                    <TableHead className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground py-1.5 h-auto">
                      Date
                    </TableHead>
                    <TableHead className="text-[10px] uppercase tracking-wider font-semibold text-muted-foreground py-1.5 h-auto text-right">
                      Duration
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((t, i) => (
                    <TableRow
                      key={`${t.title}-${t.date}-${i}`}
                      className="hover:bg-secondary/40 border-border"
                    >
                      <TableCell className="text-[12.5px] font-medium py-1.5">{t.title}</TableCell>
                      <TableCell className="py-1.5">
                        <span className="flex items-center gap-1.5 text-[12px] text-muted-foreground">
                          <Dot color={categoryColor(t.category)} />
                          {t.project || t.category}
                        </span>
                      </TableCell>
                      <TableCell className="text-[12px] text-muted-foreground tabular-nums py-1.5">
                        {fmtShortDate(t.date)}
                      </TableCell>
                      <TableCell className="text-right py-1.5">
                        <span className="text-[11px] font-semibold tabular-nums bg-secondary rounded px-1.5 py-0.5 text-muted-foreground">
                          {fmtDuration(t.minutes)}
                        </span>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </Panel>
              ),
            },
          ]}
        />
      )}
    </div>
  );
}

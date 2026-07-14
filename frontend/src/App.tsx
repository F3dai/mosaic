import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { cn } from "@/lib/utils";
import { TooltipProvider } from "@/components/ui/tooltip";
import FeedView from "./components/FeedView";
import CalendarView from "./components/CalendarView";
import TasksView from "./components/TasksView";
import StatsView from "./components/StatsView";
import ScreenshotsView from "./components/ScreenshotsView";
import AutomationView from "./components/AutomationView";
import ReflectView from "./components/ReflectView";
import SettingsView from "./components/SettingsView";
import {
  type LucideIcon,
  LayoutDashboard,
  CalendarDays,
  CheckSquare,
  BarChart2,
  Camera,
  Sparkles,
  Zap,
  SlidersHorizontal,
} from "lucide-react";

type View =
  | "feed"
  | "calendar"
  | "tasks"
  | "stats"
  | "reflect"
  | "screenshots"
  | "automation"
  | "settings";

const NAV: { id: View; label: string; Icon: LucideIcon }[] = [
  { id: "feed",        label: "Feed",        Icon: LayoutDashboard },
  { id: "calendar",    label: "Calendar",    Icon: CalendarDays },
  { id: "tasks",       label: "Tasks",       Icon: CheckSquare },
  { id: "stats",       label: "Stats",       Icon: BarChart2 },
  { id: "reflect",     label: "Reflect",     Icon: Sparkles },
  { id: "automation",  label: "Automation",  Icon: Zap },
  { id: "screenshots", label: "Screenshots", Icon: Camera },
  { id: "settings",    label: "Settings",    Icon: SlidersHorizontal },
];

function StatusDot() {
  const { data } = useQuery({ queryKey: ["health"], queryFn: api.health, staleTime: 60000 });
  const up = data?.aw === "up";
  const label = data
    ? `ActivityWatch ${data.aw} · ${data.provider} / ${data.model}`
    : "checking…";
  return (
    <span
      title={label}
      className="ml-auto shrink-0 w-[7px] h-[7px] rounded-full"
      style={{ background: up ? "#38c172" : "#e53e3e" }}
    />
  );
}

export default function App() {
  const [view, setView] = useState<View>("feed");

  return (
    <TooltipProvider>
      <div className="flex h-screen overflow-hidden bg-background">
        {/* Sidebar */}
        <aside className="w-[200px] shrink-0 flex flex-col border-r border-border bg-card overflow-y-auto">
          {/* Brand */}
          <div className="flex items-center gap-2 px-3 py-3 border-b border-border">
            <span className="w-6 h-6 rounded-[5px] bg-primary grid place-items-center text-primary-foreground font-bold text-[13px] shrink-0">
              M
            </span>
            <span className="font-semibold text-[14px] tracking-tight">Mosaic</span>
            <StatusDot />
          </div>

          {/* Nav */}
          <nav className="flex flex-col gap-0.5 px-2 py-2 flex-1">
            {NAV.map(({ id, label, Icon }) => (
              <button
                key={id}
                onClick={() => setView(id)}
                aria-current={view === id ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2.5 w-full px-2.5 py-1.5 rounded text-left text-[13px] font-medium transition-colors",
                  view === id
                    ? "bg-secondary text-foreground"
                    : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground"
                )}
              >
                <Icon size={14} className="shrink-0" />
                {label}
              </button>
            ))}
          </nav>

          {/* Footer */}
          <div className="px-3 pb-3 text-[10.5px] text-muted-foreground/60">
            time intelligence
          </div>
        </aside>

        {/* Main content */}
        <main className="flex-1 overflow-y-auto p-3">
          {view === "feed"        && <FeedView />}
          {view === "calendar"    && <CalendarView />}
          {view === "tasks"       && <TasksView />}
          {view === "stats"       && <StatsView />}
          {view === "reflect"     && <ReflectView />}
          {view === "automation"  && <AutomationView />}
          {view === "screenshots" && <ScreenshotsView />}
          {view === "settings"    && <SettingsView />}
        </main>
      </div>
    </TooltipProvider>
  );
}

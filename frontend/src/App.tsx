import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import FeedView from "./components/FeedView";
import CalendarView from "./components/CalendarView";
import TasksView from "./components/TasksView";
import StatsView from "./components/StatsView";

type View = "feed" | "calendar" | "tasks" | "stats";

const NAV: { id: View; label: string; icon: string }[] = [
  { id: "feed", label: "Feed", icon: "📰" },
  { id: "calendar", label: "Calendar", icon: "🗓️" },
  { id: "tasks", label: "Tasks", icon: "✓" },
  { id: "stats", label: "Stats", icon: "📊" },
];

function HealthDot() {
  const { data } = useQuery({ queryKey: ["health"], queryFn: api.health, staleTime: 60000 });
  const up = data?.aw === "up";
  const title = data
    ? `ActivityWatch ${data.aw} · ${data.provider} / ${data.model}`
    : "checking…";
  return <span className={`health-dot ${up ? "up" : "down"}`} title={title} />;
}

export default function App() {
  const [view, setView] = useState<View>("feed");

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">M</span>
          <span className="brand-name">Mosaic</span>
          <HealthDot />
        </div>
        {NAV.map((n) => (
          <button
            key={n.id}
            className={`nav-item${view === n.id ? " active" : ""}`}
            onClick={() => setView(n.id)}
            aria-current={view === n.id ? "page" : undefined}
          >
            <span className="ico" aria-hidden>{n.icon}</span>
            {n.label}
          </button>
        ))}
        <div className="nav-spacer" />
        <div className="nav-foot">Mosaic · time intelligence</div>
      </aside>

      <main className="main">
        {view === "feed" && <FeedView />}
        {view === "calendar" && <CalendarView />}
        {view === "tasks" && <TasksView />}
        {view === "stats" && <StatsView />}
      </main>
    </div>
  );
}

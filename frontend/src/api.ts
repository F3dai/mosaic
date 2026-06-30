// Typed fetch helpers + interfaces for the Mosaic backend.
// All requests go through the same-origin /api proxy (configured in vite.config.ts).

export type Category =
  | "Coding"
  | "Browsing"
  | "Comms"
  | "Docs"
  | "Design"
  | "Other";

const CATEGORY_COLORS: Record<string, string> = {
  Coding: "#F5A623",
  Comms: "#8B7CF6",
  Browsing: "#4FB7F0",
  Docs: "#A78BFA",
  Design: "#F0656A",
  Other: "#9AA0AA",
};

// Backend narrative categories sometimes use display names; map onto the palette.
const DISPLAY_ALIASES: Record<string, string> = {
  "Software Development": "Coding",
  Development: "Coding",
  "Research & Documentation": "Docs",
  "Research & Browsing": "Browsing",
  "Communication & Meetings": "Comms",
  Communication: "Comms",
  Documentation: "Docs",
};

export function categoryColor(name: string): string {
  if (CATEGORY_COLORS[name]) return CATEGORY_COLORS[name];
  const alias = DISPLAY_ALIASES[name];
  if (alias && CATEGORY_COLORS[alias]) return CATEGORY_COLORS[alias];
  return CATEGORY_COLORS.Other;
}

// Light tint of a category color (for calendar block backgrounds).
export function categoryTint(name: string, alpha = 0.18): string {
  const hex = categoryColor(name).replace("#", "");
  const r = parseInt(hex.slice(0, 2), 16);
  const g = parseInt(hex.slice(2, 4), 16);
  const b = parseInt(hex.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

// Darker shade of a category color (for calendar block text).
export function categoryShade(name: string, factor = 0.62): string {
  const hex = categoryColor(name).replace("#", "");
  const r = Math.round(parseInt(hex.slice(0, 2), 16) * factor);
  const g = Math.round(parseInt(hex.slice(2, 4), 16) * factor);
  const b = Math.round(parseInt(hex.slice(4, 6), 16) * factor);
  return `rgb(${r}, ${g}, ${b})`;
}

// Format minutes as Xh / X.Xh when >= 60, else Xm.
export function fmtDuration(minutes: number): string {
  if (minutes >= 60) {
    const hours = minutes / 60;
    return Number.isInteger(hours) ? `${hours}h` : `${hours.toFixed(1)}h`;
  }
  return `${Math.round(minutes)}m`;
}

// ---- Response interfaces ---------------------------------------------------

export interface Health {
  aw: "up" | "down";
  provider: string;
  model: string;
}

export interface Goals {
  total_hours: number;
  today_hours: number;
  target_hours: number;
  pct: number;
}

export interface FeedCategory {
  name: string;
  minutes: number;
  hours: number;
  pct: number;
}

export interface FeedStat {
  label: string;
  hours: number;
}

export interface FeedTask {
  title: string;
  project: string;
  category: string;
  minutes: number;
}

export interface FeedNarrative {
  headline: string;
  narrative_markdown: string;
  highlights: string[];
  focus_score: number;
}

export interface Feed {
  date: string;
  total_minutes: number;
  categories: FeedCategory[];
  stats: FeedStat[];
  tasks: FeedTask[];
  narrative: FeedNarrative | null;
}

export interface CalendarBlock {
  start: string;
  end: string;
  title: string;
  app: string;
  category: string;
  minutes: number;
}

export interface CalendarDay {
  date: string;
  weekday: string;
  day: number;
  blocks: CalendarBlock[];
}

export interface Calendar {
  week_start: string;
  days: CalendarDay[];
}

export interface DaySegment {
  category: string;
  minutes: number;
}

export interface DayBar {
  date: string;
  weekday: string;
  total_minutes: number;
  segments: DaySegment[];
}

export interface TaskRow {
  title: string;
  project: string;
  category: string;
  minutes: number;
  date: string;
}

export interface Tasks {
  bars: DayBar[];
  tasks: TaskRow[];
}

export interface CategoryTotal {
  name: string;
  minutes: number;
  hours: number;
  pct: number;
}

export interface Stats {
  days: DayBar[];
  avg_per_workday_hours: number;
  total_hours: number;
  category_totals: CategoryTotal[];
}

export interface HeatmapDay {
  date: string;
  minutes: number;
}

export interface Heatmap {
  days: HeatmapDay[];
}

export interface CoachRunResult {
  status: string;
  run_id: string;
  provider: string;
  model: string;
  latency_ms: number;
  headline: string;
}

// ---- Fetch helpers ---------------------------------------------------------

export class NotFoundError extends Error {}

async function getJSON<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (res.status === 404) {
    throw new NotFoundError(`Not found: ${url}`);
  }
  if (!res.ok) {
    throw new Error(`Request failed (${res.status}): ${url}`);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => getJSON<Health>("/api/health"),
  goals: () => getJSON<Goals>("/api/goals"),
  feed: (date: string) =>
    getJSON<Feed>(`/api/feed?date=${encodeURIComponent(date)}`),
  calendar: (date: string) =>
    getJSON<Calendar>(`/api/calendar?date=${encodeURIComponent(date)}`),
  tasks: (days = 7) => getJSON<Tasks>(`/api/tasks?days=${days}`),
  stats: (days = 7) => getJSON<Stats>(`/api/stats?days=${days}`),
  heatmap: (days = 182) => getJSON<Heatmap>(`/api/heatmap?days=${days}`),

  async runCoach(date: string): Promise<CoachRunResult> {
    const res = await fetch(`/api/coach/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ date }),
    });
    if (!res.ok) throw new Error(`Coach run failed (${res.status})`);
    return (await res.json()) as CoachRunResult;
  },
};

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
  Coding: "#4C5BD4",
  Browsing: "#2BA39B",
  Comms: "#D99A2B",
  Docs: "#8B5CF6",
  Design: "#C2557A",
  Other: "#9AA0AA",
};

// Backend narrative categories use display names; map them onto the palette too.
const DISPLAY_ALIASES: Record<string, string> = {
  Development: "Coding",
  "Research & Browsing": "Browsing",
  Communication: "Comms",
  Documentation: "Docs",
};

export function categoryColor(name: string): string {
  if (CATEGORY_COLORS[name]) return CATEGORY_COLORS[name];
  const alias = DISPLAY_ALIASES[name];
  if (alias && CATEGORY_COLORS[alias]) return CATEGORY_COLORS[alias];
  return CATEGORY_COLORS.Other;
}

// ---- Response interfaces ---------------------------------------------------

export interface Health {
  aw: "up" | "down";
  provider: string;
  model: string;
}

export interface TimelineBlock {
  start: string;
  end: string;
  app: string;
  title: string;
  minutes: number;
  category: Category;
}

export interface Timeline {
  date: string;
  total_minutes: number;
  blocks: TimelineBlock[];
}

export interface BreakdownItem {
  name: string;
  minutes: number;
  pct: number;
}

export interface Breakdown {
  date: string;
  total_minutes: number;
  by: "category" | "app";
  items: BreakdownItem[];
}

export interface NarrativeCategory {
  name: string;
  minutes: number;
  pct: number;
}

export interface Narrative {
  date: string;
  horizon: string;
  headline: string;
  narrative_markdown: string;
  highlights: string[];
  focus_score: number;
  total_active_minutes: number;
  categories: NarrativeCategory[];
  edited_by_user: boolean;
}

export interface ProjectTask {
  task: string;
  minutes: number;
  evidence_apps: string[];
  evidence_titles: string[];
}

export interface Project {
  project: string;
  confidence: number;
  minutes: number;
  apps: string[];
  tasks: ProjectTask[];
}

export interface Projects {
  date: string;
  projects: Project[];
  unassigned_minutes: number;
}

export interface Summary {
  narrative: Narrative;
  projects: Projects;
}

export interface AutomationEvidence {
  apps: string[];
  observed_sequence: string[];
  occurrences_today: number;
  sample_titles: string[];
}

export interface AutomationCandidate {
  rank: number;
  workflow_name: string;
  description: string;
  evidence: AutomationEvidence;
  est_reclaimed_minutes_per_day: number;
  suggested_tool: string;
  suggested_script_sketch: string;
  effort: "low" | "medium" | "high";
  confidence: number;
}

export interface Automation {
  date: string;
  candidates: AutomationCandidate[];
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
  timeline: (date: string) =>
    getJSON<Timeline>(`/api/timeline?date=${encodeURIComponent(date)}`),
  breakdown: (date: string, by: "category" | "app" = "category") =>
    getJSON<Breakdown>(
      `/api/breakdown?date=${encodeURIComponent(date)}&by=${by}`
    ),
  summary: (date: string) =>
    getJSON<Summary>(`/api/summary?date=${encodeURIComponent(date)}`),
  automation: (date: string) =>
    getJSON<Automation>(`/api/automation?date=${encodeURIComponent(date)}`),

  async putSummary(date: string, narrative: Narrative): Promise<Narrative> {
    const res = await fetch(`/api/summary?date=${encodeURIComponent(date)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(narrative),
    });
    if (!res.ok) throw new Error(`Save failed (${res.status})`);
    return (await res.json()) as Narrative;
  },

  async runCoach(date: string, provider?: string): Promise<CoachRunResult> {
    const res = await fetch(`/api/coach/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(provider ? { date, provider } : { date }),
    });
    if (!res.ok) throw new Error(`Coach run failed (${res.status})`);
    return (await res.json()) as CoachRunResult;
  },
};

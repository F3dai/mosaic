// Typed fetch helpers + interfaces for the Mosaic backend.
// All requests go through the same-origin /api proxy (configured in vite.config.ts).

export type Category =
  | "Coding"
  | "Browsing"
  | "Comms"
  | "Docs"
  | "Design"
  | "AI"
  | "Other";

// Dark-card values — the originals. Left unsaturated on purpose; the dark
// theme's near-black cards give them plenty of contrast as-is.
const DARK_CATEGORY_COLORS: Record<string, string> = {
  Coding: "#F5A623",
  Comms: "#8B7CF6",
  Browsing: "#4FB7F0",
  Docs: "#A78BFA",
  Design: "#F0656A",
  AI: "#34D399",
  Other: "#9AA0AA",
};

// Same hues, saturated up ~18% and darkened slightly so they hold their
// own against white cards in light mode instead of reading pastel.
const LIGHT_CATEGORY_COLORS: Record<string, string> = {
  Coding: "#FFA208",
  Comms: "#715DFF",
  Browsing: "#2DB4FE",
  Docs: "#936FFF",
  Design: "#FC444B",
  AI: "#1EDA95",
  Other: "#9AA0AA",
};

function categoryColors(): Record<string, string> {
  const isDark = document.documentElement.classList.contains("dark");
  return isDark ? DARK_CATEGORY_COLORS : LIGHT_CATEGORY_COLORS;
}

// Backend narrative categories sometimes use display names; map onto the palette.
const DISPLAY_ALIASES: Record<string, string> = {
  "Software Development": "Coding",
  Development: "Coding",
  "Research & Documentation": "Docs",
  "Research & Browsing": "Browsing",
  "Communication & Meetings": "Comms",
  Communication: "Comms",
  Documentation: "Docs",
  "AI Tools": "AI",
  "AI Assistance": "AI",
  "Research & AI Assistance": "AI",
  "Product Development & Prototyping": "Coding",
  "Infrastructure & Tooling": "Coding",
  "Meetings & Collaboration": "Comms",
  "Operations & Admin": "Other",
};

export function categoryColor(name: string): string {
  const colors = categoryColors();
  if (colors[name]) return colors[name];
  const alias = DISPLAY_ALIASES[name];
  if (alias && colors[alias]) return colors[alias];
  return colors.Other;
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

export interface PlanReviewItem {
  priority: string;
  verdict: "done" | "partial" | "untouched";
  minutes: number;
  note: string;
}

export interface CommitmentCheck {
  recommendation: string;
  verdict: "kept" | "partial" | "missed" | "unclear";
  note: string;
}

export interface FeedNarrative {
  headline: string;
  narrative_markdown: string;
  highlights: string[];
  focus_score: number;
  recommendation: string;
  plan_review: PlanReviewItem[];
  commitment_check: CommitmentCheck | null;
}

export interface Plan {
  date: string;
  priorities: string[];
  note: string | null;
}

export interface Commitment {
  date: string;
  recommendation: string;
  status: "pending" | "kept" | "partial" | "missed" | "unclear";
  evaluation_note: string | null;
  evaluated_on: string | null;
}

export interface WeeklyNarrative {
  date: string;
  headline: string;
  narrative_markdown: string;
  highlights: string[];
  focus_score: number;
  recommendation: string;
}

export interface FeedCategoryDelta {
  name: string;
  pct_delta: number;
}

export interface FeedDeltas {
  total_minutes_delta: number;
  focus_score_delta: number | null;
  categories: FeedCategoryDelta[];
}

export interface Feed {
  date: string;
  as_of: string | null;
  total_minutes: number;
  categories: FeedCategory[];
  stats: FeedStat[];
  tasks: FeedTask[];
  narrative: FeedNarrative | null;
  narrative_generated_at: string | null;
  activity_since_narrative: number | null;
  deltas: FeedDeltas | null;
  plan: Plan | null;
  commitments: Commitment[];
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

export interface TrendDay {
  date: string;
  weekday: string;
  total_minutes: number;
  first_activity_min: number | null;
  session_count: number;
  longest_session_minutes: number;
  claude_code_minutes: number;
  category_minutes: Record<string, number>;
}

export interface TrendSummary {
  avg_start_min: number | null;
  avg_total_minutes: number;
  active_days: number;
  deep_work_streak: number;
  categories: { name: string; minutes: number }[];
}

export interface Trends {
  days: TrendDay[];
  summary: TrendSummary;
}

export interface CoachRunResult {
  status: string;
  run_id: string;
  provider: string;
  model: string;
  latency_ms: number;
  headline: string;
}

export interface Screenshot {
  timestamp: string;
  image_url: string;
  text_preview: string;
  chars: number;
}

export interface Screenshots {
  date: string;
  screenshots: Screenshot[];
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

export interface RecurringAutomation {
  candidate: AutomationCandidate;
  days_seen: number;
  first_seen: string;
  last_seen: string;
}

export type AutomationStatus = "new" | "accepted" | "built" | "dismissed";

export interface BacklogEntry {
  workflow_key: string;
  workflow_name: string;
  first_seen: string;
  last_seen: string;
  days_seen: number;
  status: AutomationStatus;
  built_path: string | null;
  candidate: AutomationCandidate;
}

export interface Automation {
  date: string;
  candidates: AutomationCandidate[];
  recurring: RecurringAutomation[];
  backlog: BacklogEntry[];
}

export interface BuildResult {
  workflow_key: string;
  workflow_name: string;
  script_path: string;
  draft_path: string;
}

// ---- Settings / config -----------------------------------------------------

export interface ScreenCaptureConfig {
  enabled: boolean;
  interval_seconds: number;
  retention_days: number;
  ocr_lang: string;
  max_ocr_chars: number;
  resize_width: number;
}

export interface AudioCaptureConfig {
  enabled: boolean;
  interval_seconds: number;
  whisper_model: string;
}

export interface WebcamCaptureConfig {
  enabled: boolean;
  interval_seconds: number;
}

export interface CaptureConfig {
  screen: ScreenCaptureConfig;
  audio: AudioCaptureConfig;
  webcam: WebcamCaptureConfig;
}

export interface SourcesConfig {
  window: boolean;
  web: boolean;
  claude_code: boolean;
  metrics: boolean;
  screen: boolean;
}

export interface CoachingConfig {
  deep_session_min: number;
  switch_ceiling_per_hour: number;
  orchestration_discount: number;
}

export interface NudgeConfig {
  hour: number;
  min_active_minutes: number;
}

export interface LLMConfig {
  provider: string;
  model: string;
  automation_model: string;
}

export interface ReflectConfig {
  enabled: boolean;
  include_prompt_text: boolean;
  prompt_text_local_only: boolean;
  max_prompt_samples: number;
  model: string;
}

export interface SettingsMeta {
  config_path: string;
  exists: boolean;
  enabled?: boolean;
  llm_provider?: string;
  llm_model?: string;
}

export interface MosaicConfig {
  capture: CaptureConfig;
  sources: SourcesConfig;
  coaching: CoachingConfig;
  nudge: NudgeConfig;
  llm: LLMConfig;
  reflect: ReflectConfig;
  meta: SettingsMeta;
}

// PUT accepts a partial (nested) config; response echoes config + restart flag.
export type SettingsUpdate = {
  capture?: Partial<{
    screen: Partial<ScreenCaptureConfig>;
    audio: Partial<AudioCaptureConfig>;
    webcam: Partial<WebcamCaptureConfig>;
  }>;
  sources?: Partial<SourcesConfig>;
  coaching?: Partial<CoachingConfig>;
  nudge?: Partial<NudgeConfig>;
  llm?: Partial<LLMConfig>;
  reflect?: Partial<ReflectConfig>;
};

// ---- Reflect (daily AI-collaboration reflection) ----------------------------

export interface ReflectBaseline {
  metric: string;
  today: number;
  avg_7d: number | null;
}

export interface ReflectProject {
  project: string;
  sessions: number;
  minutes: number;
  prompts: number;
}

export interface ReflectTrendPoint {
  date: string;
  sessions: number;
  minutes: number;
  prompts: number;
}

export interface ReflectContext {
  date: string;
  sessions: number;
  minutes: number;
  prompts: number;
  assistant_msgs: number;
  tool_calls: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  per_project: ReflectProject[];
  hour_histogram: Record<string, number>;
  model_mix: Record<string, number>;
  tool_histogram: Record<string, number>;
  bash_command_types: Record<string, number>;
  top_edited_files: [string, number][];
  autonomy_ratio: number;
  read_edit_ratio: number | null;
  short_prompt_pct: number;
  slash_command_counts: Record<string, number>;
  interrupts: number;
  tool_errors: number;
  tool_error_rate: number;
  compactions: number;
  continuations: number;
  duplicate_prompts: number;
  baselines: ReflectBaseline[];
  trend_days: number;
  trend: ReflectTrendPoint[];
  most_active_weekday: string | null;
  peak_hour: number | null;
  secret_detections: { day: string; project: string; kind: string }[];
  prompt_text_included: boolean;
  omitted_samples: number;
}

export interface ReflectDimension {
  dimension: "delegation" | "description" | "discernment" | "diligence";
  rating: "developing" | "solid" | "strong";
  assessment: string;
  evidence: string[];
}

export interface ReflectAutomationTip {
  feature: string;
  tip: string;
  why: string;
}

export interface ReflectOutput {
  date: string;
  headline: string;
  summary_markdown: string;
  collaboration_style: ReflectDimension[];
  task_types: { name: string; share_pct: number; examples: string[] }[];
  findings: { kind: "efficiency" | "style" | "hygiene" | "strength"; title: string; detail: string; evidence: string[] }[];
  automation_tips: ReflectAutomationTip[];
  reflective_question: string;
}

export interface ReflectData {
  output: ReflectOutput;
  context: ReflectContext;
  meta: { date: string; provider: string; model: string; created_at: string };
  history: { date: string; provider: string; model: string; created_at: string; headline: string }[];
}

export interface ReflectRunResult {
  status: string;
  run_id: number | null;
  provider: string;
  model: string;
  latency_ms: number;
  headline: string | null;
}

export interface SettingsResult extends MosaicConfig {
  restart_required?: boolean;
}

export type RedactionAction = "drop" | "mask";

export interface Redaction {
  enabled: boolean;
  apps: string[];
  title_regex: string[];
  url_domains: string[];
  default_action: RedactionAction;
  meta?: SettingsMeta; // { exists, enabled (=active), config_path }
}

export interface LLMModels {
  providers: Record<string, string[]>;
}

export interface LLMTestResult {
  ok: boolean;
  provider: string;
  model: string;
  detail: string;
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
  trends: (days = 30) => getJSON<Trends>(`/api/trends?days=${days}`),

  screenshots: (date: string) =>
    getJSON<Screenshots>(`/api/screenshots?date=${encodeURIComponent(date)}`),

  automation: (date: string) =>
    getJSON<Automation>(`/api/automation?date=${encodeURIComponent(date)}`),

  plan: (date: string) => getJSON<Plan>(`/api/plan?date=${encodeURIComponent(date)}`),

  async setPlan(date: string, priorities: string[], note?: string): Promise<Plan> {
    const res = await fetch(`/api/plan?date=${encodeURIComponent(date)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ priorities, note: note ?? null }),
    });
    if (!res.ok) throw new Error(`Plan update failed (${res.status})`);
    return (await res.json()) as Plan;
  },

  commitments: (limit = 14) =>
    getJSON<{ commitments: Commitment[] }>(`/api/commitments?limit=${limit}`),

  weekly: () => getJSON<{ narrative: WeeklyNarrative }>("/api/weekly"),

  async setAutomationStatus(workflowKey: string, status: AutomationStatus): Promise<void> {
    const res = await fetch(`/api/automation/${encodeURIComponent(workflowKey)}/status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (!res.ok) throw new Error(`Status update failed (${res.status})`);
  },

  async buildAutomation(workflowKey: string): Promise<BuildResult> {
    const res = await fetch(`/api/automation/${encodeURIComponent(workflowKey)}/build`, {
      method: "POST",
    });
    if (!res.ok) throw new Error(`Build failed (${res.status})`);
    return (await res.json()) as BuildResult;
  },

  // The API wraps config under { config, meta }; flatten so components can read
  // config.sources / config.meta directly.
  async settings(): Promise<MosaicConfig> {
    const { config, meta } = await getJSON<{ config: Omit<MosaicConfig, "meta">; meta: SettingsMeta }>(
      "/api/settings",
    );
    return { ...config, meta };
  },

  async setSettings(partial: SettingsUpdate): Promise<SettingsResult> {
    const res = await fetch("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(partial),
    });
    if (!res.ok) throw new Error(`Settings update failed (${res.status})`);
    const { config, meta, restart_required } = (await res.json()) as {
      config: Omit<MosaicConfig, "meta">;
      meta: SettingsMeta;
      restart_required?: boolean;
    };
    return { ...config, meta, restart_required };
  },

  // The API wraps the denylist under { redaction, exists, active, path }; flatten
  // and expose file status + effective state under .meta. `active` = file exists
  // AND the denylist's own enabled flag.
  async redaction(): Promise<Redaction> {
    const { redaction, exists, active, path } = await getJSON<{
      redaction: Omit<Redaction, "meta">;
      exists: boolean;
      active: boolean;
      path: string;
    }>("/api/redaction");
    return { ...redaction, meta: { config_path: path, exists, enabled: active } };
  },

  async setRedaction(payload: Omit<Redaction, "meta">): Promise<Redaction> {
    const res = await fetch("/api/redaction", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`Redaction update failed (${res.status})`);
    const { redaction, exists, active, path } = (await res.json()) as {
      redaction: Omit<Redaction, "meta">;
      exists?: boolean;
      active?: boolean;
      path?: string;
    };
    return {
      ...redaction,
      meta: { config_path: path ?? "", exists: exists ?? true, enabled: active ?? true },
    };
  },

  llmModels: () => getJSON<LLMModels>("/api/llm/models"),

  async testLLM(provider?: string, model?: string): Promise<LLMTestResult> {
    const res = await fetch("/api/llm/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider: provider || undefined, model: model || undefined }),
    });
    if (!res.ok) throw new Error(`LLM test failed (${res.status})`);
    return (await res.json()) as LLMTestResult;
  },

  reflect: (date?: string) =>
    getJSON<ReflectData>(date ? `/api/reflect?date=${encodeURIComponent(date)}` : "/api/reflect"),

  reflectPreview: () =>
    getJSON<{ context: ReflectContext; prompt_text_included: boolean }>("/api/reflect/preview"),

  async runReflect(date?: string): Promise<ReflectRunResult> {
    const res = await fetch(`/api/reflect/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ date }),
    });
    if (!res.ok) throw new Error(`Reflect run failed (${res.status})`);
    return (await res.json()) as ReflectRunResult;
  },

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

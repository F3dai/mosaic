import { createContext, useContext, useEffect, useMemo, useState } from "react";

// ---------------------------------------------------------------------------
// Appearance: mode (light/dark/system), accent colour, font. Pure client-side
// preference — persisted to localStorage and applied as CSS variables / classes
// on <html>, so it takes effect instantly with no backend or restart.
// ---------------------------------------------------------------------------

export type ThemeMode = "light" | "dark" | "system";

export interface FontOption {
  id: string;
  label: string;
  stack: string;
}

export const FONTS: FontOption[] = [
  { id: "geist", label: "Geist (default)", stack: '"Geist Variable", "Inter", system-ui, sans-serif' },
  { id: "system", label: "System", stack: 'system-ui, -apple-system, "Segoe UI", sans-serif' },
  { id: "mono", label: "Monospace", stack: '"Geist Mono", ui-monospace, "SF Mono", Menlo, monospace' },
  { id: "serif", label: "Serif", stack: 'Georgia, "Iowan Old Style", "Times New Roman", serif' },
];

export const ACCENTS: { id: string; label: string; color: string }[] = [
  { id: "graphite", label: "Graphite", color: "#3b3b3b" },
  { id: "blue", label: "Blue", color: "#3b82f6" },
  { id: "violet", label: "Violet", color: "#7c5cff" },
  { id: "emerald", label: "Emerald", color: "#10b981" },
  { id: "amber", label: "Amber", color: "#f59e0b" },
  { id: "rose", label: "Rose", color: "#f43f5e" },
];

export interface ThemeState {
  mode: ThemeMode;
  accent: string; // hex
  fontId: string;
}

const DEFAULTS: ThemeState = { mode: "system", accent: "#3b82f6", fontId: "geist" };
const STORAGE_KEY = "mosaic.theme.v1";

function load(): ThemeState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return DEFAULTS;
    return { ...DEFAULTS, ...(JSON.parse(raw) as Partial<ThemeState>) };
  } catch {
    return DEFAULTS;
  }
}

// Pick readable foreground (black/white) for a given accent background.
function readableOn(hex: string): string {
  const h = hex.replace("#", "");
  const n = h.length === 3 ? h.split("").map((c) => c + c).join("") : h;
  const r = parseInt(n.slice(0, 2), 16);
  const g = parseInt(n.slice(2, 4), 16);
  const b = parseInt(n.slice(4, 6), 16);
  const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return lum > 0.6 ? "#111111" : "#ffffff";
}

function apply(state: ThemeState) {
  const root = document.documentElement;

  // Light / dark
  const dark =
    state.mode === "dark" ||
    (state.mode === "system" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches);
  root.classList.toggle("dark", dark);

  // Accent → --primary (+ readable foreground). ring follows primary.
  root.style.setProperty("--primary", state.accent);
  root.style.setProperty("--primary-foreground", readableOn(state.accent));
  root.style.setProperty("--ring", state.accent);

  // Font
  const font = FONTS.find((f) => f.id === state.fontId) ?? FONTS[0];
  root.style.setProperty("--font-sans", font.stack);
  root.style.fontFamily = font.stack;
}

interface ThemeCtx extends ThemeState {
  setMode: (m: ThemeMode) => void;
  setAccent: (c: string) => void;
  setFont: (id: string) => void;
  reset: () => void;
}

const Ctx = createContext<ThemeCtx | null>(null);

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<ThemeState>(load);

  useEffect(() => {
    apply(state);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      /* ignore */
    }
  }, [state]);

  // React to OS light/dark changes while in "system" mode.
  useEffect(() => {
    if (state.mode !== "system") return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => apply(state);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [state]);

  const value = useMemo<ThemeCtx>(
    () => ({
      ...state,
      setMode: (mode) => setState((s) => ({ ...s, mode })),
      setAccent: (accent) => setState((s) => ({ ...s, accent })),
      setFont: (fontId) => setState((s) => ({ ...s, fontId })),
      reset: () => setState(DEFAULTS),
    }),
    [state],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useTheme(): ThemeCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error("useTheme must be used within ThemeProvider");
  return c;
}

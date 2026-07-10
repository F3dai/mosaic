import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type MosaicConfig,
  type Redaction,
  type RedactionAction,
  type SettingsUpdate,
} from "../api";
import { Empty, Panel, PanelSkeleton, SectionLabel } from "./shared";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { Loader2, ShieldAlert, ShieldCheck, RotateCcw } from "lucide-react";

// ---- small styled form primitives (no ui/ Input exists) --------------------

const inputCls =
  "w-full text-[12px] rounded border border-border bg-card px-2 py-1.5 leading-relaxed focus:outline-none focus:ring-1 focus:ring-primary/40 disabled:opacity-50 disabled:cursor-not-allowed";

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11.5px] font-medium text-foreground">{label}</span>
      {children}
      {hint && <span className="text-[10.5px] text-muted-foreground leading-snug">{hint}</span>}
    </label>
  );
}

function NumField({
  label,
  hint,
  value,
  step,
  disabled,
  onChange,
}: {
  label: string;
  hint?: string;
  value: number;
  step?: number;
  disabled?: boolean;
  onChange: (n: number) => void;
}) {
  return (
    <Field label={label} hint={hint}>
      <input
        type="number"
        step={step ?? 1}
        value={Number.isFinite(value) ? value : 0}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value === "" ? 0 : Number(e.target.value))}
        className={cn(inputCls, "tabular-nums")}
      />
    </Field>
  );
}

function TextField({
  label,
  hint,
  value,
  placeholder,
  disabled,
  onChange,
}: {
  label: string;
  hint?: string;
  value: string;
  placeholder?: string;
  disabled?: boolean;
  onChange: (s: string) => void;
}) {
  return (
    <Field label={label} hint={hint}>
      <input
        type="text"
        value={value}
        placeholder={placeholder}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        className={inputCls}
      />
    </Field>
  );
}

function Toggle({
  checked,
  disabled,
  onChange,
}: {
  checked: boolean;
  disabled?: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        "relative inline-flex h-[18px] w-[32px] shrink-0 items-center rounded-full transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 disabled:opacity-40 disabled:cursor-not-allowed",
        checked ? "bg-primary" : "bg-border"
      )}
    >
      <span
        className={cn(
          "inline-block h-[14px] w-[14px] rounded-full bg-white shadow-sm transition-transform",
          checked ? "translate-x-[16px]" : "translate-x-[2px]"
        )}
      />
    </button>
  );
}

function ToggleRow({
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  label: React.ReactNode;
  hint?: string;
  checked: boolean;
  disabled?: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-1.5">
      <div className="min-w-0">
        <div className="text-[12px] font-medium text-foreground">{label}</div>
        {hint && <div className="text-[10.5px] text-muted-foreground leading-snug">{hint}</div>}
      </div>
      <Toggle checked={checked} disabled={disabled} onChange={onChange} />
    </div>
  );
}

function SaveButton({
  onClick,
  pending,
  disabled,
}: {
  onClick: () => void;
  pending: boolean;
  disabled?: boolean;
}) {
  return (
    <Button
      size="sm"
      className="h-7 text-[11px]"
      onClick={onClick}
      disabled={pending || disabled}
    >
      {pending ? <Loader2 size={12} className="animate-spin" /> : "Save"}
    </Button>
  );
}

function RestartNote() {
  return (
    <div className="mt-2.5 flex items-start gap-2 rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-2 text-[11px] text-amber-700 dark:text-amber-400">
      <RotateCcw size={13} className="mt-0.5 shrink-0" />
      <span>
        Restart the capture service to apply:{" "}
        <code className="font-mono text-[10.5px]">systemctl --user restart mosaic-screen</code>
      </span>
    </div>
  );
}

// ---- main view -------------------------------------------------------------

export default function SettingsView() {
  const {
    data: config,
    isLoading,
    isError,
  } = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const { data: redaction } = useQuery({ queryKey: ["redaction"], queryFn: api.redaction });

  if (isLoading) {
    return (
      <div className="mx-auto max-w-[720px] space-y-3">
        <PanelSkeleton rows={4} />
        <PanelSkeleton rows={6} />
        <PanelSkeleton rows={4} />
      </div>
    );
  }
  if (isError || !config) {
    return (
      <div className="mx-auto max-w-[720px]">
        <Panel title="Settings">
          <Empty>Could not load settings.</Empty>
        </Panel>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[720px] space-y-3 pb-8">
      <div className="px-0.5">
        <h1 className="text-[15px] font-semibold tracking-tight">Settings</h1>
        <p className="text-[11.5px] text-muted-foreground">
          {config.meta.exists ? (
            <>
              Reading from <code className="font-mono">{config.meta.config_path}</code>
            </>
          ) : (
            <>
              No config file yet — showing defaults. Saving writes{" "}
              <code className="font-mono">{config.meta.config_path}</code>.
            </>
          )}
        </p>
      </div>

      <SourcesSection config={config} />
      <CaptureSection config={config} />
      <CoachingSection config={config} />
      <NudgeSection config={config} />
      <LLMSection config={config} />
      <RedactionSection redaction={redaction} />
    </div>
  );
}

// Shared mutation hook for settings sections.
function useSettingsSave() {
  const qc = useQueryClient();
  const [restart, setRestart] = useState(false);
  const mutation = useMutation({
    mutationFn: (patch: SettingsUpdate) => api.setSettings(patch),
    onSuccess: (res) => {
      setRestart(Boolean(res.restart_required));
      qc.invalidateQueries({ queryKey: ["settings"] });
      qc.invalidateQueries({ queryKey: ["health"] });
    },
  });
  return { mutation, restart };
}

// ---- Sources ---------------------------------------------------------------

const SOURCE_META: { key: keyof MosaicConfig["sources"]; label: string; hint: string }[] = [
  { key: "window", label: "Window activity", hint: "Foreground app + window titles" },
  { key: "web", label: "Web", hint: "Browser URLs and page titles" },
  { key: "claude_code", label: "Claude Code", hint: "Local coding-agent sessions" },
  { key: "screen", label: "Screen OCR", hint: "Text extracted from screenshots" },
  { key: "metrics", label: "Metrics", hint: "Derived focus / switching stats" },
];

function SourcesSection({ config }: { config: MosaicConfig }) {
  const { mutation } = useSettingsSave();
  const [s, setS] = useState(config.sources);
  useEffect(() => setS(config.sources), [config.sources]);

  return (
    <Panel
      title="Sources"
      action={<SaveButton onClick={() => mutation.mutate({ sources: s })} pending={mutation.isPending} />}
    >
      <p className="mb-1 text-[11px] text-muted-foreground leading-relaxed">
        Which signals the coaching pipeline is allowed to read.
      </p>
      <div className="divide-y divide-border/60">
        {SOURCE_META.map(({ key, label, hint }) => (
          <ToggleRow
            key={key}
            label={label}
            hint={hint}
            checked={s[key]}
            onChange={(v) => setS({ ...s, [key]: v })}
          />
        ))}
      </div>
    </Panel>
  );
}

// ---- Capture ---------------------------------------------------------------

function ExpBadge() {
  return (
    <Badge variant="outline" className="ml-1.5 h-4 text-[9.5px] font-medium">
      experimental — not yet implemented
    </Badge>
  );
}

function CaptureSection({ config }: { config: MosaicConfig }) {
  const { mutation, restart } = useSettingsSave();
  const [c, setC] = useState(config.capture);
  useEffect(() => setC(config.capture), [config.capture]);

  const screen = c.screen;
  const audio = c.audio;
  const webcam = c.webcam;

  return (
    <Panel
      title="Capture"
      action={<SaveButton onClick={() => mutation.mutate({ capture: c })} pending={mutation.isPending} />}
    >
      {/* Screen */}
      <SectionLabel>Screen</SectionLabel>
      <ToggleRow
        label="Enable screen capture"
        hint="Periodic screenshots with on-device OCR"
        checked={screen.enabled}
        onChange={(v) => setC({ ...c, screen: { ...screen, enabled: v } })}
      />
      <div className="mt-2 grid grid-cols-2 gap-3">
        <NumField
          label="Interval (seconds)"
          value={screen.interval_seconds}
          onChange={(n) => setC({ ...c, screen: { ...screen, interval_seconds: n } })}
        />
        <NumField
          label="Retention (days)"
          value={screen.retention_days}
          onChange={(n) => setC({ ...c, screen: { ...screen, retention_days: n } })}
        />
        <TextField
          label="OCR language"
          hint="Tesseract lang code, e.g. eng"
          value={screen.ocr_lang}
          onChange={(v) => setC({ ...c, screen: { ...screen, ocr_lang: v } })}
        />
        <NumField
          label="Max OCR chars"
          value={screen.max_ocr_chars}
          onChange={(n) => setC({ ...c, screen: { ...screen, max_ocr_chars: n } })}
        />
        <NumField
          label="Resize width (px)"
          hint="Downscale before OCR"
          value={screen.resize_width}
          onChange={(n) => setC({ ...c, screen: { ...screen, resize_width: n } })}
        />
      </div>

      {/* Audio */}
      <div className="mt-4 border-t border-border/60 pt-3">
        <SectionLabel>
          <span className="inline-flex items-center">Audio<ExpBadge /></span>
        </SectionLabel>
        <ToggleRow
          label="Enable audio capture"
          checked={audio.enabled}
          onChange={(v) => setC({ ...c, audio: { ...audio, enabled: v } })}
        />
        <div className="mt-2 grid grid-cols-2 gap-3">
          <NumField
            label="Interval (seconds)"
            value={audio.interval_seconds}
            disabled
            onChange={(n) => setC({ ...c, audio: { ...audio, interval_seconds: n } })}
          />
          <TextField
            label="Whisper model"
            value={audio.whisper_model}
            disabled
            onChange={(v) => setC({ ...c, audio: { ...audio, whisper_model: v } })}
          />
        </div>
      </div>

      {/* Webcam */}
      <div className="mt-4 border-t border-border/60 pt-3">
        <SectionLabel>
          <span className="inline-flex items-center">Webcam<ExpBadge /></span>
        </SectionLabel>
        <ToggleRow
          label="Enable webcam capture"
          checked={webcam.enabled}
          onChange={(v) => setC({ ...c, webcam: { ...webcam, enabled: v } })}
        />
        <div className="mt-2 grid grid-cols-2 gap-3">
          <NumField
            label="Interval (seconds)"
            value={webcam.interval_seconds}
            disabled
            onChange={(n) => setC({ ...c, webcam: { ...webcam, interval_seconds: n } })}
          />
        </div>
      </div>

      {restart && <RestartNote />}
    </Panel>
  );
}

// ---- Coaching --------------------------------------------------------------

function CoachingSection({ config }: { config: MosaicConfig }) {
  const { mutation } = useSettingsSave();
  const [c, setC] = useState(config.coaching);
  useEffect(() => setC(config.coaching), [config.coaching]);

  return (
    <Panel
      title="Coaching"
      action={<SaveButton onClick={() => mutation.mutate({ coaching: c })} pending={mutation.isPending} />}
    >
      <div className="grid grid-cols-2 gap-3">
        <NumField
          label="Deep session (min)"
          hint="Uninterrupted minutes to count as deep work"
          step={0.5}
          value={c.deep_session_min}
          onChange={(n) => setC({ ...c, deep_session_min: n })}
        />
        <NumField
          label="Switch ceiling / hour"
          hint="Context switches above this hurt the focus score"
          step={0.5}
          value={c.switch_ceiling_per_hour}
          onChange={(n) => setC({ ...c, switch_ceiling_per_hour: n })}
        />
        <NumField
          label="Orchestration discount"
          hint="0–1 weight for agent-orchestrated switching"
          step={0.05}
          value={c.orchestration_discount}
          onChange={(n) => setC({ ...c, orchestration_discount: n })}
        />
      </div>
    </Panel>
  );
}

// ---- Nudge -----------------------------------------------------------------

function NudgeSection({ config }: { config: MosaicConfig }) {
  const { mutation } = useSettingsSave();
  const [c, setC] = useState(config.nudge);
  useEffect(() => setC(config.nudge), [config.nudge]);

  return (
    <Panel
      title="Nudge"
      action={<SaveButton onClick={() => mutation.mutate({ nudge: c })} pending={mutation.isPending} />}
    >
      <div className="grid grid-cols-2 gap-3">
        <NumField
          label="Nudge hour (0–23)"
          hint="Local hour the midday nudge fires"
          value={c.hour}
          onChange={(n) => setC({ ...c, hour: n })}
        />
        <NumField
          label="Min active minutes"
          hint="Skip the nudge below this much activity"
          step={0.5}
          value={c.min_active_minutes}
          onChange={(n) => setC({ ...c, min_active_minutes: n })}
        />
      </div>
    </Panel>
  );
}

// ---- LLM -------------------------------------------------------------------

const PROVIDERS = ["openrouter", "ollama", "claude_code", "mock"] as const;

function LLMSection({ config }: { config: MosaicConfig }) {
  const { mutation } = useSettingsSave();
  const [c, setC] = useState(config.llm);
  useEffect(() => setC(config.llm), [config.llm]);

  return (
    <Panel
      title="LLM"
      action={<SaveButton onClick={() => mutation.mutate({ llm: c })} pending={mutation.isPending} />}
    >
      <div className="grid grid-cols-2 gap-3">
        <Field label="Provider" hint="Env MOSAIC_LLM_PROVIDER still overrides this">
          <select
            value={c.provider}
            onChange={(e) => setC({ ...c, provider: e.target.value })}
            className={inputCls}
          >
            <option value="">(default)</option>
            {PROVIDERS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </Field>
        <TextField
          label="Model"
          placeholder="e.g. anthropic/claude-3.5-sonnet"
          value={c.model}
          onChange={(v) => setC({ ...c, model: v })}
        />
      </div>
    </Panel>
  );
}

// ---- Redaction -------------------------------------------------------------

const REDACTION_ACTIONS: RedactionAction[] = ["drop", "hash", "keep"];

function linesToList(s: string): string[] {
  return s
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);
}

function RedactionSection({ redaction }: { redaction: Redaction | undefined }) {
  const qc = useQueryClient();
  const [apps, setApps] = useState("");
  const [titles, setTitles] = useState("");
  const [domains, setDomains] = useState("");
  const [action, setAction] = useState<RedactionAction>("drop");

  useEffect(() => {
    if (!redaction) return;
    setApps(redaction.apps.join("\n"));
    setTitles(redaction.title_regex.join("\n"));
    setDomains(redaction.url_domains.join("\n"));
    setAction(redaction.default_action);
  }, [redaction]);

  const save = useMutation({
    mutationFn: () =>
      api.setRedaction({
        apps: linesToList(apps),
        title_regex: linesToList(titles),
        url_domains: linesToList(domains),
        default_action: action,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["redaction"] }),
  });

  // Redaction is DISABLED when the file is absent, or (fallback) no rules exist.
  const noRules =
    !redaction ||
    (redaction.apps.length === 0 &&
      redaction.title_regex.length === 0 &&
      redaction.url_domains.length === 0);
  const disabled = redaction?.meta ? redaction.meta.exists === false : noRules;

  return (
    <Panel
      title="Redaction"
      action={<SaveButton onClick={() => save.mutate()} pending={save.isPending} />}
    >
      {disabled ? (
        <div className="mb-3 flex items-start gap-2.5 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2.5">
          <ShieldAlert size={16} className="mt-0.5 shrink-0 text-destructive" />
          <div className="text-[11.5px] leading-relaxed">
            <span className="font-semibold text-destructive">Redaction is OFF.</span>{" "}
            <span className="text-foreground">
              Nothing is filtered before it reaches the coaching pipeline — window titles,
              URLs and OCR text are stored as-is. Add rules below and save to turn on the
              privacy filter.
            </span>
          </div>
        </div>
      ) : (
        <div className="mb-3 flex items-center gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-[11.5px] text-emerald-700 dark:text-emerald-400">
          <ShieldCheck size={15} className="shrink-0" />
          <span>Redaction is active. Matching activity is filtered before capture.</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3">
        <Field label="Apps" hint="One app name per line — matched exactly">
          <textarea
            rows={3}
            value={apps}
            onChange={(e) => setApps(e.target.value)}
            placeholder={"1Password\nSignal"}
            className={cn(inputCls, "resize-y font-mono text-[11px]")}
          />
        </Field>
        <Field label="Title regex" hint="One regular expression per line, matched against window titles">
          <textarea
            rows={3}
            value={titles}
            onChange={(e) => setTitles(e.target.value)}
            placeholder={"(?i)password\\n(?i)bank"}
            className={cn(inputCls, "resize-y font-mono text-[11px]")}
          />
        </Field>
        <Field label="URL domains" hint="One domain per line — matched against browser URLs">
          <textarea
            rows={3}
            value={domains}
            onChange={(e) => setDomains(e.target.value)}
            placeholder={"mail.google.com\nmybank.com"}
            className={cn(inputCls, "resize-y font-mono text-[11px]")}
          />
        </Field>
        <Field label="Default action" hint="What to do with matched activity">
          <select
            value={action}
            onChange={(e) => setAction(e.target.value as RedactionAction)}
            className={inputCls}
          >
            {REDACTION_ACTIONS.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        </Field>
      </div>
    </Panel>
  );
}

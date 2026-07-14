import { useCallback, useEffect, useRef, useState } from "react";
import RGL, { WidthProvider, type Layout } from "react-grid-layout";
import { GripVertical, RotateCcw } from "lucide-react";
import { cn } from "@/lib/utils";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

const GridLayout = WidthProvider(RGL);

const GRID_COLS = 12;
const ROW_H = 8;
const MARGIN = 12;

export interface GridPanel {
  id: string;
  node: React.ReactNode;
}

interface Persisted {
  layout: Layout[];
  manual: string[]; // ids the user has resized — auto-fit no longer touches them
}

// px height of content -> number of grid rows (accounting for row margins).
function pxToRows(px: number): number {
  return Math.max(2, Math.ceil((px + MARGIN) / (ROW_H + MARGIN)));
}

function load(storageKey: string, defaults: Layout[]): Persisted {
  try {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return { layout: defaults, manual: [] };
    const saved = JSON.parse(raw) as Persisted;
    const byId = new Map((saved.layout ?? []).map((l) => [l.i, l]));
    return {
      layout: defaults.map((d) => byId.get(d.i) ?? d),
      manual: saved.manual ?? [],
    };
  } catch {
    return { layout: defaults, manual: [] };
  }
}

/** One draggable/resizable cell. The cell frame clips + scrolls; the inner
 * content renders at its natural height and is measured for auto-fit — unless
 * the user has manually resized it (pinned), in which case the content (and
 * its panel background) stretches to fill the chosen size instead of leaving
 * a gap below/beside it. */
function GridCell({
  manual,
  onMeasure,
  children,
}: {
  manual: boolean;
  onMeasure: (px: number) => void;
  children: React.ReactNode;
}) {
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = contentRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => onMeasure(el.offsetHeight));
    ro.observe(el);
    onMeasure(el.offsetHeight);
    return () => ro.disconnect();
  }, [onMeasure]);

  return (
    <div className="group relative h-full overflow-hidden rounded-md">
      <span
        className="mosaic-drag absolute right-1 top-1 z-10 cursor-grab rounded p-0.5 text-muted-foreground/40 opacity-0 transition-opacity hover:text-foreground group-hover:opacity-100 active:cursor-grabbing"
        title="Drag to move"
      >
        <GripVertical size={13} />
      </span>
      {/* Cell scrolls only when the user shrinks it below its content. */}
      <div className="h-full overflow-auto">
        <div
          ref={contentRef}
          className={cn(manual && "mosaic-cell-fill flex h-full flex-col")}
        >
          {children}
        </div>
      </div>
    </div>
  );
}

/**
 * A persisted, draggable + resizable panel grid.
 *
 * By default every panel auto-fits its content height (measured live), so there
 * are no empty gaps. Once the user resizes a panel it is pinned and auto-fit
 * leaves it alone. Layout + the pinned set persist to localStorage.
 */
export default function DashboardGrid({
  storageKey,
  defaultLayout,
  panels,
}: {
  storageKey: string;
  defaultLayout: Layout[];
  panels: GridPanel[];
}) {
  const [{ layout, manual }, setState] = useState<Persisted>(() => load(storageKey, defaultLayout));
  const manualRef = useRef(new Set(manual));

  const persist = useCallback(
    (nextLayout: Layout[]) => {
      const payload: Persisted = { layout: nextLayout, manual: [...manualRef.current] };
      try {
        localStorage.setItem(storageKey, JSON.stringify(payload));
      } catch {
        /* storage disabled/full */
      }
    },
    [storageKey],
  );

  // Auto-fit a panel's row height to its measured content, unless the user has
  // pinned it by resizing. Only writes when the height actually changes.
  const onMeasure = useCallback(
    (id: string, px: number) => {
      if (manualRef.current.has(id)) return;
      const rows = pxToRows(px);
      setState((s) => {
        const item = s.layout.find((l) => l.i === id);
        if (!item || item.h === rows) return s;
        const nextLayout = s.layout.map((l) => (l.i === id ? { ...l, h: rows } : l));
        return { ...s, layout: nextLayout };
      });
    },
    [],
  );

  const onDragStop = (next: Layout[]) => {
    setState((s) => ({ ...s, layout: next }));
    persist(next);
  };

  const onResizeStop = (next: Layout[], _o: Layout, item: Layout) => {
    manualRef.current.add(item.i); // pin: stop auto-fitting this one
    setState((s) => ({ ...s, layout: next, manual: [...manualRef.current] }));
    persist(next);
  };

  const reset = () => {
    manualRef.current = new Set();
    localStorage.removeItem(storageKey);
    setState({ layout: defaultLayout.map((l) => ({ ...l })), manual: [] });
  };

  return (
    <div>
      <div className="mb-1 flex items-center justify-end gap-2">
        <span className="text-[10px] text-muted-foreground/50">drag the grip · resize from the corner</span>
        <button
          onClick={reset}
          className="flex items-center gap-1 text-[10.5px] text-muted-foreground/70 transition-colors hover:text-foreground"
          title="Restore the default arrangement and re-enable auto-fit"
        >
          <RotateCcw size={10} /> Reset layout
        </button>
      </div>
      <GridLayout
        className="layout"
        layout={layout}
        cols={GRID_COLS}
        rowHeight={ROW_H}
        margin={[MARGIN, MARGIN]}
        containerPadding={[0, 0]}
        draggableHandle=".mosaic-drag"
        draggableCancel=".no-drag"
        onDragStop={onDragStop}
        onResizeStop={onResizeStop}
        resizeHandles={["se"]}
        compactType="vertical"
      >
        {panels.map((p) => (
          <div key={p.id}>
            <GridCell manual={manual.includes(p.id)} onMeasure={(px) => onMeasure(p.id, px)}>
              {p.node}
            </GridCell>
          </div>
        ))}
      </GridLayout>
    </div>
  );
}

import { useState } from "react";
import RGL, { WidthProvider, type Layout } from "react-grid-layout";
import { GripVertical, RotateCcw } from "lucide-react";
import "react-grid-layout/css/styles.css";
import "react-resizable/css/styles.css";

const GridLayout = WidthProvider(RGL);

const GRID_COLS = 12;
const ROW_H = 10;

export interface GridPanel {
  id: string;
  node: React.ReactNode;
}

function loadLayout(storageKey: string, defaults: Layout[]): Layout[] {
  try {
    const raw = localStorage.getItem(storageKey);
    if (!raw) return defaults;
    const saved = JSON.parse(raw) as Layout[];
    const byId = new Map(saved.map((l) => [l.i, l]));
    // Keep known panels only; fall back to the default slot for any new panel.
    return defaults.map((d) => byId.get(d.i) ?? d);
  } catch {
    return defaults;
  }
}

/** One draggable/resizable cell: a drag grip in the corner, contents scroll. */
function GridCell({ children }: { children: React.ReactNode }) {
  return (
    <div className="group relative h-full overflow-hidden rounded-md">
      <span
        className="mosaic-drag absolute right-1 top-1 z-10 cursor-grab rounded p-0.5 text-muted-foreground/40 opacity-0 transition-opacity hover:text-foreground group-hover:opacity-100 active:cursor-grabbing"
        title="Drag to move"
      >
        <GripVertical size={13} />
      </span>
      {children}
    </div>
  );
}

/**
 * A persisted, draggable + resizable panel grid. Layout is saved to
 * localStorage under `storageKey`; "Reset layout" restores `defaultLayout`.
 * Each panel should render a <Panel fill> so it stretches to its cell.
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
  const [layout, setLayout] = useState<Layout[]>(() => loadLayout(storageKey, defaultLayout));

  const onLayoutChange = (next: Layout[]) => {
    setLayout(next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      /* storage disabled/full — layout just won't persist */
    }
  };

  const reset = () => {
    localStorage.removeItem(storageKey);
    setLayout(defaultLayout.map((l) => ({ ...l })));
  };

  return (
    <div>
      <div className="mb-1 flex justify-end">
        <button
          onClick={reset}
          className="flex items-center gap-1 text-[10.5px] text-muted-foreground/70 transition-colors hover:text-foreground"
          title="Restore the default panel arrangement"
        >
          <RotateCcw size={10} /> Reset layout
        </button>
      </div>
      <GridLayout
        className="layout"
        layout={layout}
        cols={GRID_COLS}
        rowHeight={ROW_H}
        margin={[12, 12]}
        containerPadding={[0, 0]}
        draggableHandle=".mosaic-drag"
        draggableCancel=".no-drag"
        onLayoutChange={onLayoutChange}
        resizeHandles={["se"]}
        compactType="vertical"
      >
        {panels.map((p) => (
          <div key={p.id}>
            <GridCell>{p.node}</GridCell>
          </div>
        ))}
      </GridLayout>
    </div>
  );
}

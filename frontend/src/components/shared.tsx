import { cn } from "@/lib/utils";
import { Card as SCard, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

/* Panel — consistent section card used by all views.
 *
 * The header is a plain flex row (title left, action right) — we deliberately
 * do NOT use shadcn's CardHeader here, whose CSS-grid slot layout drops a
 * plain action <div> onto its own row.
 *
 * `fill` makes the card stretch to its parent's height with the body scrolling,
 * so it fills a resizable dashboard grid cell instead of leaving a gap. */
export function Panel({
  title,
  action,
  noPad,
  fill,
  className,
  children,
}: {
  title?: React.ReactNode;
  action?: React.ReactNode;
  noPad?: boolean;
  fill?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <SCard
      className={cn(
        "rounded-md border-border shadow-none bg-card",
        fill && "h-full",
        className,
      )}
    >
      {title && (
        <div className="flex items-center justify-between gap-2 px-3 pt-2.5">
          <div className="font-heading text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            {title}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}
      <CardContent
        className={cn(
          noPad ? "p-0" : "px-3 py-2.5",
          title ? "pt-2" : "",
          fill && "min-h-0 flex-1 overflow-auto",
        )}
      >
        {children}
      </CardContent>
    </SCard>
  );
}

/* Dot — category color indicator */
export function Dot({ color, size = 7 }: { color: string; size?: number }) {
  return (
    <span
      className="inline-block rounded-full flex-none shrink-0"
      style={{ width: size, height: size, background: color }}
    />
  );
}

/* Empty state */
export function Empty({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-muted-foreground text-center py-5 text-[12px]">{children}</p>
  );
}

/* Loading skeleton rows */
export function PanelSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <SCard className="rounded-md border-border shadow-none">
      <CardContent className="px-3 py-2.5 flex flex-col gap-2">
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className={cn("h-3.5", i === 0 ? "w-2/3" : "w-full")} />
        ))}
      </CardContent>
    </SCard>
  );
}

/* Section label */
export function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground mb-1.5">
      {children}
    </p>
  );
}

import { cn } from "@/lib/utils";
import { Card as SCard, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

/* Panel — consistent section card used by all views */
export function Panel({
  title,
  action,
  noPad,
  className,
  children,
}: {
  title?: React.ReactNode;
  action?: React.ReactNode;
  noPad?: boolean;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <SCard className={cn("rounded-md border-border shadow-none bg-card", className)}>
      {title && (
        <CardHeader className="px-3 pt-2.5 pb-0 flex-row items-center justify-between space-y-0">
          <CardTitle className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            {title}
          </CardTitle>
          {action && <div className="ml-auto">{action}</div>}
        </CardHeader>
      )}
      <CardContent className={cn(noPad ? "p-0" : "px-3 py-2.5", title ? "pt-2" : "")}>{children}</CardContent>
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

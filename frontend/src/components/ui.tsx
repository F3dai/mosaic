import React from "react";
import { categoryColor } from "../api";

export function Dot({ color }: { color: string }) {
  return <span className="dot" style={{ background: color }} />;
}

export function CategoryChip({ name, label }: { name: string; label: string }) {
  return (
    <span className="chip">
      <Dot color={categoryColor(name)} />
      {label}
    </span>
  );
}

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <div className={`card${className ? " " + className : ""}`}>{children}</div>;
}

export function Skeleton({ height = 16, width = "100%" }: { height?: number; width?: number | string }) {
  return <div className="skeleton" style={{ height, width }} />;
}

export function CardSkeleton({ lines = 4 }: { lines?: number }) {
  return (
    <Card>
      <Skeleton height={20} width="40%" />
      <div style={{ height: 18 }} />
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} style={{ marginBottom: 12 }}>
          <Skeleton height={14} width={`${90 - i * 8}%`} />
        </div>
      ))}
    </Card>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="empty">{children}</div>;
}

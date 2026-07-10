import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Screenshot } from "../api";
import { Empty, PanelSkeleton } from "./shared";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";

function todayISO(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", {
    hour: "numeric", minute: "2-digit", hour12: true,
  });
}

function shiftDate(iso: string, d: number): string {
  const dt = new Date(iso + "T00:00:00");
  dt.setDate(dt.getDate() + d);
  return dt.toISOString().slice(0, 10);
}

function dayLabel(iso: string): string {
  return new Date(iso + "T00:00:00").toLocaleDateString("en-US", {
    weekday: "long", month: "long", day: "numeric",
  });
}

interface ThumbProps {
  shot: Screenshot;
  onClick: () => void;
}

function Thumb({ shot, onClick }: ThumbProps) {
  return (
    <button
      onClick={onClick}
      className="group relative overflow-hidden rounded-md border border-border bg-secondary focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      style={{ aspectRatio: "16/10" }}
    >
      <img
        src={shot.image_url}
        alt={fmtTime(shot.timestamp)}
        className="w-full h-full object-cover transition-transform duration-300 ease-out group-hover:scale-105"
        loading="lazy"
      />
      {/* timestamp badge — visible on hover */}
      <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/70 to-transparent px-2 py-1.5 translate-y-full transition-transform duration-300 ease-out group-hover:translate-y-0">
        <span className="text-[10px] font-medium text-white tabular-nums">
          {fmtTime(shot.timestamp)}
        </span>
      </div>
    </button>
  );
}

interface LightboxProps {
  shots: Screenshot[];
  index: number;
  onClose: () => void;
  onNav: (i: number) => void;
}

function Lightbox({ shots, index, onClose, onNav }: LightboxProps) {
  const shot = shots[index];
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-5xl w-full p-0 overflow-hidden bg-[#111] border-none">
        <div className="relative flex flex-col">
          {/* image */}
          <div className="relative">
            <img
              src={shot.image_url}
              alt={fmtTime(shot.timestamp)}
              className="w-full h-auto block"
            />
            {/* nav arrows */}
            {index > 0 && (
              <button
                onClick={() => onNav(index - 1)}
                className="absolute left-3 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-black/50 text-white hover:bg-black/80 transition-colors"
              >
                <ChevronLeft size={20} />
              </button>
            )}
            {index < shots.length - 1 && (
              <button
                onClick={() => onNav(index + 1)}
                className="absolute right-3 top-1/2 -translate-y-1/2 p-1.5 rounded-full bg-black/50 text-white hover:bg-black/80 transition-colors"
              >
                <ChevronRight size={20} />
              </button>
            )}
          </div>
          {/* metadata bar */}
          <div className="px-4 py-3 bg-[#1a1a1a] flex items-center justify-between gap-4">
            <span className="text-[12px] text-zinc-400 tabular-nums">
              {fmtTime(shot.timestamp)}
            </span>
            <p className="text-[11px] text-zinc-500 line-clamp-2 flex-1">
              {shot.text_preview}
            </p>
            <span className="text-[11px] text-zinc-600 shrink-0">
              {index + 1} / {shots.length}
            </span>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function ScreenshotsView() {
  const [date, setDate] = useState(todayISO);
  const [lightbox, setLightbox] = useState<number | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["screenshots", date],
    queryFn: () => api.screenshots(date),
  });

  const shots = data?.screenshots ?? [];

  return (
    <div className="flex flex-col gap-4 p-3 h-full">
      {/* header */}
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => setDate(d => shiftDate(d, -1))}>
          <ChevronLeft size={15} />
        </Button>
        <span className="text-[13px] font-medium text-foreground">{dayLabel(date)}</span>
        <Button
          variant="ghost" size="icon" className="h-7 w-7"
          onClick={() => setDate(d => shiftDate(d, 1))}
          disabled={date >= todayISO()}
        >
          <ChevronRight size={15} />
        </Button>
        <span className="ml-auto text-[12px] text-muted-foreground">
          {shots.length} captures
        </span>
      </div>

      {/* grid */}
      {isLoading ? (
        <PanelSkeleton rows={4} />
      ) : isError ? (
        <Empty>Could not load screenshots.</Empty>
      ) : shots.length === 0 ? (
        <Empty>No screenshots captured for this day yet.</Empty>
      ) : (
        <div
          className="grid gap-2"
          style={{ gridTemplateColumns: "repeat(auto-fill, minmax(200px, 1fr))" }}
        >
          {shots.map((shot, i) => (
            <Thumb key={shot.timestamp} shot={shot} onClick={() => setLightbox(i)} />
          ))}
        </div>
      )}

      {/* lightbox */}
      {lightbox !== null && (
        <Lightbox
          shots={shots}
          index={lightbox}
          onClose={() => setLightbox(null)}
          onNav={setLightbox}
        />
      )}
    </div>
  );
}

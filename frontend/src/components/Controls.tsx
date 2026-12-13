"use client";

import { cx } from "@/lib/seats";

const SPEEDS = [1, 2, 4];

export function Controls({
  cursor,
  total,
  playing,
  speed,
  markers,
  onToggle,
  onSeek,
  onSpeed,
}: {
  cursor: number;
  total: number;
  playing: boolean;
  speed: number;
  markers: { index: number; label: string }[];
  onToggle: () => void;
  onSeek: (cursor: number) => void;
  onSpeed: (speed: number) => void;
}) {
  const pct = (i: number) => (total > 1 ? ((i - 1) / (total - 1)) * 100 : 0);
  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        onClick={() => onSeek(Math.max(1, cursor - 1))}
        className="hidden h-9 w-9 place-items-center rounded-md border border-line text-zinc-300 hover:bg-panel-2 sm:grid"
        aria-label="Previous move"
      >
        ⏮
      </button>
      <button
        type="button"
        onClick={onToggle}
        className="grid h-10 w-10 place-items-center rounded-full bg-zinc-100 text-ink hover:bg-white"
        aria-label={playing ? "Pause" : "Play"}
      >
        {playing ? "❚❚" : "▶"}
      </button>
      <button
        type="button"
        onClick={() => onSeek(Math.min(total, cursor + 1))}
        className="hidden h-9 w-9 place-items-center rounded-md border border-line text-zinc-300 hover:bg-panel-2 sm:grid"
        aria-label="Next move"
      >
        ⏭
      </button>

      <div className="relative flex-1 pt-4">
        {markers.map((m) => (
          <button
            key={m.index}
            type="button"
            onClick={() => onSeek(m.index)}
            className="group absolute top-0 -translate-x-1/2"
            style={{ left: `${pct(m.index)}%` }}
            aria-label={`Jump to ${m.label}`}
          >
            <span className={cx("block h-2.5 w-px", m.index <= cursor ? "bg-zinc-300" : "bg-zinc-600")} />
            <span className="pointer-events-none absolute -top-5 left-1/2 hidden -translate-x-1/2 whitespace-nowrap rounded bg-panel-2 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300 group-hover:block">
              {m.label}
            </span>
          </button>
        ))}
        <input
          type="range"
          min={1}
          max={total}
          value={cursor}
          onChange={(e) => onSeek(Number(e.target.value))}
          className="w-full accent-red-500"
          aria-label="Timeline"
        />
      </div>

      <div className="flex overflow-hidden rounded-md border border-line font-mono text-xs">
        {SPEEDS.map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => onSpeed(s)}
            className={cx("px-2 py-1.5", s === speed ? "bg-zinc-100 text-ink" : "text-zinc-400 hover:bg-panel-2")}
          >
            {s}×
          </button>
        ))}
      </div>
      <span className="hidden w-14 text-right font-mono text-[11px] text-muted md:block">
        {cursor}/{total}
      </span>
    </div>
  );
}

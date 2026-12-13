"use client";

import { useMemo } from "react";
import { findMoments, type MomentKind } from "@/lib/moments";
import { cx } from "@/lib/seats";
import type { GameLog } from "@/lib/types";
import { SectionLabel } from "./bits";

const TONES: Record<MomentKind, { label: string; className: string }> = {
  lie: { label: "LIE", className: "border-lie/50 text-lie" },
  plot: { label: "PLOT", className: "border-fuchsia-400/50 text-fuchsia-300" },
  innocent: { label: "WRONG BURN", className: "border-lie/50 text-lie" },
  caught: { label: "CAUGHT", className: "border-op/50 text-op" },
  raid: { label: "RAID", className: "border-zinc-500/60 text-zinc-300" },
};

/** Key moments of the game; click one to jump there. Spoilers stay hidden while classified. */
export function Moments({
  log,
  cursor,
  revealed,
  onSeek,
}: {
  log: GameLog;
  cursor: number;
  revealed: boolean;
  onSeek: (index: number) => void;
}) {
  const moments = useMemo(() => findMoments(log), [log]);
  if (!moments.length) return null;
  return (
    <div className="mt-2 px-1">
      <div className="flex items-baseline justify-between">
        <SectionLabel>Key moments</SectionLabel>
        {!revealed && (
          <span className="text-[11px] text-muted">Declassify to see spoilers</span>
        )}
      </div>
      <div className="scrollbar-thin mt-2 flex gap-2 overflow-x-auto pb-1">
        {moments.map((moment) => {
          const tone = TONES[moment.kind];
          const reached = cursor >= moment.index;
          return (
            <button
              key={`${moment.kind}-${moment.index}`}
              type="button"
              onClick={() => onSeek(moment.index)}
              disabled={!revealed}
              className={cx(
                "min-w-52 max-w-64 shrink-0 rounded-lg border bg-panel/80 p-2.5 text-left transition",
                revealed ? "hover:bg-panel-2" : "cursor-not-allowed",
                reached ? "border-line" : "border-line/60 opacity-70",
              )}
            >
              <span
                className={cx(
                  "rounded-sm border px-1 font-mono text-[9px] font-bold tracking-widest",
                  tone.className,
                )}
              >
                {tone.label}
              </span>
              {revealed ? (
                <>
                  <div className="mt-1.5 text-sm font-semibold text-zinc-100">{moment.title}</div>
                  <div className="mt-0.5 line-clamp-2 text-xs text-zinc-400">{moment.detail}</div>
                </>
              ) : (
                <div className="mt-2 space-y-1.5" aria-label="Classified">
                  <div className="h-2.5 w-3/4 rounded-sm bg-zinc-600/40" />
                  <div className="h-2 w-full rounded-sm bg-zinc-700/40" />
                </div>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}

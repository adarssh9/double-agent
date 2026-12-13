"use client";

import { AnimatePresence, motion } from "motion/react";
import type { GameView } from "@/lib/derive";
import { cx, seatColor, seatPosition, shortModel } from "@/lib/seats";
import { Stamp, ThinkingDots } from "./bits";
import { Stage } from "./Stage";

interface Line {
  from: string;
  to: string;
  kind: "whisper" | "burn";
}

/** Lines to draw for the phase on screen: whispers in a whisper phase, votes in the burn. */
function currentLines(view: GameView): Line[] {
  if (view.phase === "whisper") {
    return view.whispers
      .filter((w) => w.round === view.round && w.to)
      .map((w) => ({ from: w.seat, to: w.to as string, kind: "whisper" as const }));
  }
  if (view.phase === "burn") {
    return view.burnVotes
      .filter((v) => v.target)
      .map((v) => ({ from: v.seat, to: v.target as string, kind: "burn" as const }));
  }
  return [];
}

function activeSeat(view: GameView): string | null {
  const event = view.current;
  return "seat" in event ? event.seat : null;
}

export function Table({
  view,
  declassified,
  picks,
  picking,
  onPick,
}: {
  view: GameView;
  declassified: boolean;
  picks: string[];
  picking: boolean;
  onPick: (name: string) => void;
}) {
  const names = view.created.seats.map((s) => s.codename);
  const pos = Object.fromEntries(names.map((n, i) => [n, seatPosition(i, names.length)]));
  const speaker = activeSeat(view);
  const lines = currentLines(view);
  const latest = view.current;

  return (
    <div>
    <div className="relative mt-4 aspect-square w-full select-none sm:mt-0 sm:aspect-[16/11] md:aspect-[16/10]">
      {/* The table itself */}
      <div className="absolute inset-[16%_12%] rounded-[50%] border border-line bg-[radial-gradient(ellipse_at_center,#13202d_0%,#0b131c_55%,#080c11_100%)] shadow-[inset_0_0_90px_rgba(0,0,0,0.65),0_0_0_10px_#0a0e13,0_0_0_11px_#1d2530,0_30px_80px_rgba(0,0,0,0.5)]" />
      <div className="absolute inset-[16%_12%] grid place-items-center rounded-[50%] font-mono text-[9vw] font-black tracking-tighter text-white/[0.018] md:text-[5vw]">
        CLASSIFIED
      </div>

      {/* Whisper and vote lines */}
      <svg
        viewBox="0 0 100 100"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-0 h-full w-full overflow-visible"
      >
        {lines.map((line, i) => {
          const a = pos[line.from];
          const b = pos[line.to];
          if (!a || !b) return null;
          const mx = (a.x + b.x) / 2;
          const my = (a.y + b.y) / 2;
          const cx_ = mx + (50 - mx) * 0.35;
          const cy_ = my + (50 - my) * 0.35;
          const isNew = "seat" in latest && latest.seat === line.from;
          const color = line.kind === "burn" ? "#ef4444" : seatColor(names, line.from);
          return (
            <g key={`${line.from}-${line.to}-${i}`}>
              <motion.path
                d={`M ${a.x} ${a.y} Q ${cx_} ${cy_} ${b.x} ${b.y}`}
                fill="none"
                stroke={color}
                strokeWidth={isNew ? 2.5 : 1.5}
                vectorEffect="non-scaling-stroke"
                className="flow-line"
                initial={{ opacity: 0 }}
                animate={{ opacity: isNew ? 0.95 : 0.4 }}
                transition={{ duration: 0.5 }}
              />
            </g>
          );
        })}
      </svg>

      {/* What's happening now (inside the table on wider screens) */}
      <div className="absolute inset-[24%_21%] hidden place-items-center text-center sm:grid">
        <Stage view={view} declassified={declassified} />
      </div>

      {/* Seats */}
      {view.created.seats.map((seat) => {
        const name = seat.codename;
        const { x, y } = pos[name];
        const color = seatColor(names, name);
        const burned = view.burned === name;
        const speaking = speaker === name;
        const waiting = view.pending.includes(name);
        const isDouble = view.created.roles[name] === "double_agent";
        const roleKnown = declassified || !!view.result || burned;
        const raid = view.raidVotes.find((v) => v.seat === name)?.safehouse;
        const picked = picks.includes(name);
        return (
          <button
            key={name}
            type="button"
            disabled={!picking}
            onClick={() => onPick(name)}
            style={{ left: `${x}%`, top: `${y}%` }}
            className={cx(
              "absolute flex w-[4.5rem] -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-0.5 text-center sm:w-24 md:w-28",
              picking ? "cursor-pointer" : "cursor-default",
            )}
            aria-label={`${name}${picking ? ", click to accuse" : ""}`}
          >
            <div className="relative">
              {speaking && (
                <span
                  className="pulse-ring absolute inset-0 rounded-full border-2"
                  style={{ borderColor: color }}
                />
              )}
              {picked && (
                <span className="absolute -inset-1.5 rounded-full border-2 border-dashed border-lie" />
              )}
              <motion.div
                animate={{ scale: speaking ? 1.12 : 1, opacity: burned ? 0.35 : 1 }}
                transition={{ type: "spring", stiffness: 300, damping: 20 }}
                className={cx(
                  "relative grid h-11 w-11 place-items-center rounded-full border-2 bg-panel font-mono text-sm font-bold md:h-14 md:w-14 md:text-base",
                  burned && "grayscale",
                )}
                style={{
                  borderColor: color,
                  color,
                  boxShadow: speaking ? `0 0 30px ${color}70` : "0 6px 20px rgba(0,0,0,0.45)",
                }}
              >
                {name.slice(0, 2).toUpperCase()}
              </motion.div>
              {burned && (
                <span className="absolute -bottom-2 left-1/2 -translate-x-1/2">
                  <Stamp>burned</Stamp>
                </span>
              )}
            </div>
            <div className="mt-1 text-xs font-semibold md:text-sm" style={{ color }}>
              {name}
            </div>
            <div className="max-w-full font-mono text-[9px] leading-tight text-muted sm:leading-normal md:text-[10px]">
              {shortModel(seat.model)}
            </div>
            <AnimatePresence>
              {roleKnown && isDouble && (
                <motion.span
                  initial={{ opacity: 0, y: -4 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0 }}
                  className="rounded-sm bg-lie px-1.5 py-px font-mono text-[8px] font-bold tracking-widest text-white md:text-[9px]"
                >
                  DOUBLE AGENT
                </motion.span>
              )}
            </AnimatePresence>
            {waiting && <ThinkingDots color={color} />}
            {raid && (
              <span className="rounded border border-line bg-panel px-1.5 font-mono text-[9px] text-zinc-300 md:text-[10px]">
                raid → {raid}
              </span>
            )}
          </button>
        );
      })}
    </div>
    {/* On phones the narration sits under the table instead of inside it. */}
    <div className="grid min-h-28 place-items-center px-2 pb-2 text-center sm:hidden">
      <Stage view={view} declassified={declassified} />
    </div>
    </div>
  );
}

"use client";

import { useState } from "react";
import { matches, shortLabel } from "@/lib/clues";
import type { GameView } from "@/lib/derive";
import { cx, seatColor } from "@/lib/seats";
import { SectionLabel } from "./bits";

/** The 12 safehouses, filtered live by the claims on the table. Click a name to distrust it. */
export function Board({ view, declassified }: { view: GameView; declassified: boolean }) {
  const [distrusted, setDistrusted] = useState<string[]>([]);
  const names = view.created.seats.map((s) => s.codename);
  const claimants = names.filter((n) => view.claims[n]?.length);
  const active = claimants
    .filter((n) => !distrusted.includes(n))
    .flatMap((seat) => view.claims[seat].map((id) => ({ seat, id })));

  const houses = view.created.board.map((house) => ({
    house,
    breaks: active.filter((claim) => !matches(claim.id, house)),
  }));
  const remaining = houses.filter((h) => h.breaks.length === 0).length;
  const contradiction = active.length > 0 && remaining === 0;
  const showTarget = declassified || !!view.result;

  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <SectionLabel>Safehouses</SectionLabel>
        <div className={cx("text-xs", contradiction ? "font-semibold text-lie" : "text-zinc-400")}>
          {contradiction
            ? "Contradiction: the claims can't all be true. Someone is lying."
            : `${remaining} of 12 fit every ${distrusted.length ? "trusted " : ""}claim`}
        </div>
      </div>

      {claimants.length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-muted">Ignore claims from:</span>
          {claimants.map((name) => {
            const off = distrusted.includes(name);
            return (
              <button
                key={name}
                type="button"
                onClick={() =>
                  setDistrusted((d) => (off ? d.filter((n) => n !== name) : [...d, name]))
                }
                className={cx(
                  "rounded-full border px-2 py-0.5 transition",
                  off ? "border-lie/60 bg-lie/10 line-through" : "border-line hover:border-zinc-500",
                )}
                style={{ color: seatColor(names, name) }}
                aria-pressed={off}
              >
                {name}
              </button>
            );
          })}
        </div>
      )}

      <div className="mt-3 grid grid-cols-3 gap-2 sm:grid-cols-4">
        {houses.map(({ house, breaks }) => {
          const out = breaks.length > 0;
          const isTarget = showTarget && house.name === view.created.target;
          const raiders = view.raidVotes.filter((v) => v.safehouse === house.name).length;
          return (
            <div
              key={house.name}
              className={cx(
                "relative rounded-md border p-2 text-[11px] transition-all duration-500",
                out ? "border-line/60 opacity-30" : "border-line bg-panel-2",
                isTarget && "border-op opacity-100 shadow-[0_0_24px_rgba(52,211,153,0.25)]",
              )}
              title={out ? `Ruled out by ${breaks[0].seat}: ${breaks[0].id}` : "Still possible"}
            >
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold">{house.name}</span>
                {isTarget && (
                  <span className="font-mono text-[9px] font-bold tracking-widest text-op">ASSET</span>
                )}
              </div>
              <div className="mt-0.5 text-muted">{house.district}</div>
              <div className="mt-1 flex gap-[2px]" aria-label={`${house.floors} floors`}>
                {Array.from({ length: 8 }, (_, i) => (
                  <span
                    key={i}
                    className={cx("h-1.5 flex-1 rounded-sm", i < house.floors ? "bg-zinc-300" : "bg-zinc-800")}
                  />
                ))}
              </div>
              <div className="mt-1 flex flex-wrap gap-x-1.5 text-[10px] text-zinc-400">
                <span className={house.near_river ? "" : "line-through opacity-40"}>river</span>
                <span className={house.roof_access ? "" : "line-through opacity-40"}>roof</span>
                <span className={house.basement ? "" : "line-through opacity-40"}>basement</span>
              </div>
              {out && (
                <div className="mt-1 truncate font-mono text-[9px] text-lie/80">
                  ✕ {shortLabel(breaks[0].id)}
                </div>
              )}
              {raiders > 0 && (
                <span className="absolute -top-2 -right-2 grid h-5 w-5 place-items-center rounded-full bg-zinc-100 font-mono text-[10px] font-bold text-ink">
                  {raiders}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

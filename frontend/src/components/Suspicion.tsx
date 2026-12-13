"use client";

import type { GameView } from "@/lib/derive";
import { cx, seatColor } from "@/lib/seats";
import { SectionLabel } from "./bits";

/** Who suspects whom: each row is one agent's latest 0-10 scores. */
export function Suspicion({ view, declassified }: { view: GameView; declassified: boolean }) {
  const names = view.created.seats.map((s) => s.codename);
  const scorers = names.filter((n) => view.suspicion[n]);
  const reveal = declassified || !!view.result;
  const isDouble = (n: string) => view.created.roles[n] === "double_agent";

  const consensus = names.map((suspect) => {
    const scores = scorers
      .filter((s) => s !== suspect)
      .map((s) => view.suspicion[s][suspect])
      .filter((v): v is number => typeof v === "number");
    return scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null;
  });

  return (
    <div>
      <div className="flex items-baseline justify-between">
        <SectionLabel>Suspicion</SectionLabel>
        <span className="text-xs text-muted">row = who suspects · 0 trusted → 10 traitor</span>
      </div>
      {scorers.length === 0 ? (
        <p className="mt-6 text-center text-sm text-muted">Nobody has spoken yet.</p>
      ) : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-separate border-spacing-1 text-center text-[11px]">
            <thead>
              <tr>
                <th />
                {names.map((n) => (
                  <th
                    key={n}
                    className={cx("pb-1 font-semibold", reveal && isDouble(n) && "underline decoration-lie decoration-2 underline-offset-4")}
                    style={{ color: seatColor(names, n) }}
                  >
                    {n}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {scorers.map((row) => (
                <tr key={row}>
                  <th className="pr-1 text-right font-semibold" style={{ color: seatColor(names, row) }}>
                    {row}
                    {reveal && isDouble(row) && <span className="ml-1 text-lie">●</span>}
                  </th>
                  {names.map((col) => {
                    const score = view.suspicion[row]?.[col];
                    if (col === row || typeof score !== "number")
                      return <td key={col} className="rounded bg-zinc-900/60 text-zinc-700">·</td>;
                    return (
                      <td
                        key={col}
                        className="h-8 rounded font-mono font-semibold transition-colors duration-500"
                        style={{
                          background: `rgba(239, 68, 68, ${0.08 + (score / 10) * 0.8})`,
                          color: score >= 6 ? "#fff" : "#d4d4d8",
                        }}
                      >
                        {score}
                      </td>
                    );
                  })}
                </tr>
              ))}
              <tr>
                <th className="pt-2 pr-1 text-right font-mono text-[10px] text-muted">avg</th>
                {consensus.map((value, i) => (
                  <td key={names[i]} className="pt-2">
                    <div className="mx-auto h-1.5 w-full overflow-hidden rounded bg-zinc-800">
                      <div
                        className="h-full rounded bg-lie transition-all duration-500"
                        style={{ width: `${((value ?? 0) / 10) * 100}%` }}
                      />
                    </div>
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

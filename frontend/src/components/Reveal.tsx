"use client";

import { motion } from "motion/react";
import { aiDetectionRate, type GameView } from "@/lib/derive";
import { cx, seatColor, shortModel } from "@/lib/seats";
import type { GameLog } from "@/lib/types";
import { SectionLabel, Stamp } from "./bits";

/** End of game: who was who, how the viewer did, and the numbers. */
export function Reveal({
  log,
  view,
  picks,
  onReplay,
  onClose,
}: {
  log: GameLog;
  view: GameView;
  picks: string[];
  onReplay: () => void;
  onClose: () => void;
}) {
  const result = view.result;
  if (!result) return null;
  const names = view.created.seats.map((s) => s.codename);
  const doubles = names.filter((n) => view.created.roles[n] === "double_agent");
  const caught = picks.filter((p) => doubles.includes(p)).length;
  const ai = aiDetectionRate(view);
  const operativesWin = result.winner === "operative";

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="fixed inset-0 z-40 grid place-items-center bg-black/70 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <motion.div
        initial={{ y: 30, scale: 0.97 }}
        animate={{ y: 0, scale: 1 }}
        transition={{ type: "spring", stiffness: 260, damping: 24 }}
        className="scrollbar-thin max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-xl border border-line bg-panel p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-label="Game result"
      >
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <SectionLabel>Debrief</SectionLabel>
            <h2 className="mt-1 text-3xl font-semibold tracking-tight">Raid on {result.raid}</h2>
            <p className="text-zinc-400">
              The asset was in <span className="font-semibold text-zinc-100">{result.target}</span>
              {result.tie_break && " (tied vote, decided at random)"}.
            </p>
          </div>
          <Stamp tone={operativesWin ? "op" : "lie"} className="mt-2 text-base">
            {operativesWin ? "operatives win" : "double agents win"}
          </Stamp>
        </div>

        {picks.length > 0 && (
          <div className="mt-5 rounded-lg border border-line bg-panel-2 p-4">
            <SectionLabel>Your read</SectionLabel>
            <p className="mt-1 text-lg">
              You accused {picks.join(" and ")} and caught{" "}
              <b className={caught === 2 ? "text-op" : caught === 1 ? "text-safe" : "text-lie"}>
                {caught} of 2
              </b>{" "}
              traitors.
            </p>
            {ai !== null && (
              <p className="text-sm text-zinc-400">
                The AI Operatives’ top-two suspects were right {Math.round(ai * 100)}% of the time.
              </p>
            )}
          </div>
        )}

        <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-3">
          {view.created.seats.map((seat) => {
            const isDouble = view.created.roles[seat.codename] === "double_agent";
            return (
              <div
                key={seat.codename}
                className={cx("rounded-lg border p-3", isDouble ? "border-lie/60 bg-lie/5" : "border-line")}
              >
                <div className="font-semibold" style={{ color: seatColor(names, seat.codename) }}>
                  {seat.codename}
                </div>
                <div className="font-mono text-[11px] text-muted">{shortModel(seat.model)}</div>
                <div className={cx("mt-1 text-xs font-semibold", isDouble ? "text-lie" : "text-zinc-300")}>
                  {isDouble ? "DOUBLE AGENT" : "Operative"}
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-5 overflow-x-auto">
          <SectionLabel>Post-game report</SectionLabel>
          <table className="mt-2 w-full text-left text-xs">
            <thead className="text-muted">
              <tr>
                <th className="py-1 pr-3 font-medium">Agent</th>
                <th className="pr-3 font-medium">Lies</th>
                <th className="pr-3 font-medium" title="Suspicion on real traitors minus suspicion on fellow Operatives">
                  Read
                </th>
                <th className="pr-3 font-medium">Rejected</th>
                <th className="pr-3 font-medium">Tokens</th>
                <th className="font-medium">Speed</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {log.summary.map((row) => (
                <tr key={row.codename} className="border-t border-line/60">
                  <td className="py-1.5 pr-3 font-sans font-semibold" style={{ color: seatColor(names, row.codename) }}>
                    {row.codename}
                  </td>
                  <td className="pr-3">{row.lies ? `${row.lies} (${row.safe_lies} safe)` : "–"}</td>
                  <td className="pr-3">
                    {row.detective === null ? "–" : `${row.detective > 0 ? "+" : ""}${row.detective.toFixed(1)}`}
                  </td>
                  <td className="pr-3">{row.rejected}</td>
                  <td className="pr-3">
                    {row.calls ? (row.prompt_tokens + row.completion_tokens).toLocaleString() : "–"}
                  </td>
                  <td>{row.tokens_per_second ? `${Math.round(row.tokens_per_second)} tok/s` : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="mt-6 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-line px-4 py-2 text-sm text-zinc-300 hover:bg-panel-2"
          >
            Inspect the board
          </button>
          <button
            type="button"
            onClick={onReplay}
            className="rounded-md bg-zinc-100 px-4 py-2 text-sm font-semibold text-ink hover:bg-white"
          >
            Watch again
          </button>
        </div>
      </motion.div>
    </motion.div>
  );
}

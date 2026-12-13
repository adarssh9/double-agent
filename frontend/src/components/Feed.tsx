"use client";

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef } from "react";
import { describe } from "@/lib/clues";
import type { GameView } from "@/lib/derive";
import { shortModel } from "@/lib/seats";
import type { GameEvent, GameLog } from "@/lib/types";
import { AgentName, Redacted, SectionLabel, Stamp } from "./bits";

const PHASE_NAMES = { talk: "Talk", whisper: "Whispers", burn: "Burn vote", raid: "Raid vote" };

/** The intercept feed: every move so far, newest at the bottom. */
export function Feed({
  log,
  view,
  declassified,
}: {
  log: GameLog;
  view: GameView;
  declassified: boolean;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [view.cursor]);

  const names = view.created.seats.map((s) => s.codename);
  const models = Object.fromEntries(view.created.seats.map((s) => [s.codename, s.model]));
  const items = log.events.slice(1, view.cursor);

  const roleBadge = (name: string) =>
    (declassified || view.result) && view.created.roles[name] === "double_agent" ? (
      <span className="rounded-sm bg-lie/90 px-1 font-mono text-[9px] font-bold tracking-wider text-white">
        DA
      </span>
    ) : null;

  function render(event: GameEvent) {
    switch (event.type) {
      case "phase_started":
        return (
          <div className="flex items-center gap-3 pt-3 pb-1">
            <div className="h-px flex-1 bg-line" />
            <SectionLabel>
              Round {event.round} · {PHASE_NAMES[event.phase]}
            </SectionLabel>
            <div className="h-px flex-1 bg-line" />
          </div>
        );
      case "spoke":
        return (
          <div className="rounded-lg border border-line bg-panel/80 p-3">
            <div className="flex items-center gap-2 text-sm">
              <AgentName names={names} name={event.seat} />
              {roleBadge(event.seat)}
              <span className="font-mono text-[10px] text-muted">
                {shortModel(models[event.seat] ?? "")}
              </span>
            </div>
            <p className="mt-1 text-[15px] leading-snug text-zinc-100">“{event.message}”</p>
            {event.claimed_clue && (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded border border-line bg-ink px-1.5 py-0.5 font-mono">
                  {event.claimed_clue}
                </span>
                <span className="text-zinc-500">the asset {describe(event.claimed_clue)}</span>
                {declassified && event.lie === "false" && <Stamp>lie</Stamp>}
                {declassified && event.lie === "safe" && <Stamp tone="safe">safe lie</Stamp>}
              </div>
            )}
            {event.thought && (
              <div className="mt-2 border-l-2 border-line pl-2">
                <SectionLabel className="mb-0.5">private thought</SectionLabel>
                <Redacted
                  text={event.thought}
                  revealed={declassified}
                  className="text-[13px] leading-relaxed text-zinc-400 italic"
                />
              </div>
            )}
          </div>
        );
      case "whispered":
        return (
          <div className="rounded-md border border-dashed border-line px-3 py-2 text-sm">
            <div>
              <AgentName names={names} name={event.seat} />{" "}
              {event.to ? (
                <>
                  <span className="text-muted">⇢</span> <AgentName names={names} name={event.to} />
                </>
              ) : (
                <span className="text-muted">keeps quiet</span>
              )}
            </div>
            {event.to && (
              <Redacted
                text={event.message}
                revealed={declassified}
                className="mt-1 text-[13px] text-zinc-300 italic"
              />
            )}
          </div>
        );
      case "burn_voted":
        return (
          <div className="px-1 text-sm">
            <AgentName names={names} name={event.seat} />{" "}
            {event.target ? (
              <>
                <span className="text-muted">votes to burn</span> <AgentName names={names} name={event.target} />
              </>
            ) : (
              <span className="text-muted">abstains</span>
            )}
            {declassified && event.thought && (
              <p className="mt-0.5 text-xs text-zinc-500 italic">{event.thought}</p>
            )}
          </div>
        );
      case "burn_resolved":
        return (
          <div
            className={
              "rounded-lg border p-3 text-sm " +
              (event.role === "double_agent" ? "border-op/50 bg-op/5" : "border-lie/50 bg-lie/5")
            }
          >
            {event.burned ? (
              <>
                <AgentName names={names} name={event.burned} /> is <b>burned</b>.{" "}
                {event.role === "double_agent"
                  ? "They were a Double Agent."
                  : "They were an innocent Operative."}
              </>
            ) : (
              "The vote splits. Nobody is burned."
            )}
          </div>
        );
      case "raid_voted":
        return (
          <div className="px-1 text-sm">
            <AgentName names={names} name={event.seat} /> <span className="text-muted">raids</span>{" "}
            <span className="font-mono">{event.safehouse}</span>
            {declassified && event.thought && (
              <p className="mt-0.5 text-xs text-zinc-500 italic">{event.thought}</p>
            )}
          </div>
        );
      case "action_rejected":
        return (
          <div className="px-1 font-mono text-[11px] text-safe/80">
            ⚠ {event.seat}’s reply rejected (try {event.attempt}): {event.errors[0]}
          </div>
        );
      case "game_over":
        return (
          <div
            className={
              "rounded-lg border p-3 " +
              (event.winner === "operative" ? "border-op/60 bg-op/10" : "border-lie/60 bg-lie/10")
            }
          >
            <div className="font-semibold">
              Raid on {event.raid}. The asset was in {event.target}.
            </div>
            <div className={event.winner === "operative" ? "text-op" : "text-lie"}>
              {event.winner === "operative" ? "Operatives win." : "Double Agents win."}
            </div>
          </div>
        );
      default:
        return null;
    }
  }

  return (
    <div
      ref={scroller}
      className="scrollbar-thin h-full space-y-2 overflow-y-auto pr-1"
      aria-live="polite"
    >
      <AnimatePresence initial={false}>
        {items.map((event, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25 }}
          >
            {render(event)}
          </motion.div>
        ))}
      </AnimatePresence>
      {items.length === 0 && (
        <p className="pt-8 text-center text-sm text-muted">The game is about to begin…</p>
      )}
    </div>
  );
}

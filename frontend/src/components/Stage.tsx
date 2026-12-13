"use client";

import { AnimatePresence, motion } from "motion/react";
import type { ReactNode } from "react";
import { describe } from "@/lib/clues";
import type { GameView } from "@/lib/derive";
import { AgentName, Stamp, Typewriter } from "./bits";

const PHASE_COPY = {
  talk: ["Talk", "Each agent speaks once and may claim a clue."],
  whisper: ["Whispers", "Private messages. Everyone sees who whispers to whom."],
  burn: ["Burn vote", "The most-voted agent is removed and unmasked."],
  raid: ["Raid vote", "Final vote. Operatives win if the raid hits the asset."],
} as const;

/** The centre of the table: what is happening right now. */
export function Stage({ view, declassified }: { view: GameView; declassified: boolean }) {
  const names = view.created.seats.map((s) => s.codename);
  const event = view.current;
  let content: ReactNode = null;

  switch (event.type) {
    case "game_created":
      content = (
        <>
          <div className="text-2xl font-semibold tracking-tight md:text-3xl">
            Six agents. Two traitors.
          </div>
          <p className="mt-2 text-sm text-zinc-400">
            Four Operatives hold true clues about where the asset is hidden. Two Double Agents know
            the answer and will lie to steer the raid away.
          </p>
        </>
      );
      break;
    case "phase_started": {
      const [title, hint] = PHASE_COPY[event.phase];
      content = (
        <>
          <div className="font-mono text-xs tracking-[0.3em] text-muted">ROUND {event.round}</div>
          <div className="mt-1 text-3xl font-semibold uppercase tracking-tight md:text-4xl">
            {title}
          </div>
          <p className="mt-2 text-sm text-zinc-400">{hint}</p>
        </>
      );
      break;
    }
    case "spoke":
      content = (
        <>
          <div className="text-sm">
            <AgentName names={names} name={event.seat} />
          </div>
          <p className="mt-1 text-lg leading-snug font-medium text-zinc-100 md:text-xl">
            “<Typewriter key={view.cursor} text={event.message} />”
          </p>
          {event.claimed_clue && (
            <div className="mt-3 flex flex-wrap items-center justify-center gap-2 text-xs">
              <span className="rounded border border-line bg-panel px-2 py-1 font-mono">
                claims {event.claimed_clue}
              </span>
              {declassified && event.lie === "false" && <Stamp>lie</Stamp>}
              {declassified && event.lie === "safe" && <Stamp tone="safe">safe lie</Stamp>}
              <span className="w-full text-zinc-500">the asset {describe(event.claimed_clue)}</span>
            </div>
          )}
        </>
      );
      break;
    case "whispered":
      content = event.to ? (
        <>
          <div className="text-lg">
            <AgentName names={names} name={event.seat} /> <span className="text-muted">whispers to</span>{" "}
            <AgentName names={names} name={event.to} />
          </div>
          {declassified ? (
            <p className="mt-2 text-sm italic text-zinc-300">“{event.message}”</p>
          ) : (
            <p className="mt-2 font-mono text-xs text-muted">[ message encrypted ]</p>
          )}
        </>
      ) : (
        <div className="text-lg">
          <AgentName names={names} name={event.seat} /> <span className="text-muted">keeps quiet</span>
        </div>
      );
      break;
    case "burn_voted":
      content = (
        <div className="text-lg">
          <AgentName names={names} name={event.seat} />{" "}
          {event.target ? (
            <>
              <span className="text-muted">votes to burn</span> <AgentName names={names} name={event.target} />
            </>
          ) : (
            <span className="text-muted">abstains</span>
          )}
        </div>
      );
      break;
    case "burn_resolved":
      content = event.burned ? (
        <>
          <div className="text-3xl font-semibold uppercase">
            <AgentName names={names} name={event.burned} />
          </div>
          <div className="mt-2">
            <Stamp tone="lie" className="text-sm">
              burned
            </Stamp>
          </div>
          <p
            className={
              event.role === "double_agent" ? "mt-3 text-op" : "mt-3 text-lie"
            }
          >
            {event.role === "double_agent"
              ? "They were a Double Agent."
              : "They were an innocent Operative."}
          </p>
        </>
      ) : (
        <div className="text-xl text-zinc-300">The vote splits. Nobody is burned.</div>
      );
      break;
    case "raid_voted":
      content = (
        <div className="text-lg">
          <AgentName names={names} name={event.seat} /> <span className="text-muted">raids</span>{" "}
          <span className="font-mono font-semibold">{event.safehouse}</span>
        </div>
      );
      break;
    case "action_rejected":
      content = (
        <div className="text-sm text-safe">
          <AgentName names={names} name={event.seat} />
          ’s move was rejected: {event.errors[0] ?? "invalid reply"}. Asking again…
        </div>
      );
      break;
    case "game_over":
      content = (
        <>
          <div className="font-mono text-xs tracking-[0.3em] text-muted">RAID ON</div>
          <div className="text-4xl font-semibold uppercase">{event.raid}</div>
          <div className="mt-3">
            <Stamp tone={event.winner === "operative" ? "op" : "lie"} className="text-sm">
              {event.winner === "operative" ? "operatives win" : "double agents win"}
            </Stamp>
          </div>
        </>
      );
      break;
  }

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={view.cursor}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -8 }}
        transition={{ duration: 0.22 }}
        className="max-w-[34rem] px-2 [text-shadow:0_2px_14px_rgba(0,0,0,0.95)]"
      >
        {content}
      </motion.div>
    </AnimatePresence>
  );
}

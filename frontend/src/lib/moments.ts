// Finds the dramatic beats of a game so viewers can jump straight to them.
import type { GameCreated, GameLog } from "./types";

export type MomentKind = "lie" | "plot" | "innocent" | "caught" | "raid";

export interface Moment {
  /** Timeline position (number of events applied) that shows this moment. */
  index: number;
  kind: MomentKind;
  title: string;
  detail: string;
}

function clip(text: string, length: number): string {
  return text.length > length ? `${text.slice(0, length - 1).trimEnd()}…` : text;
}

export function findMoments(log: GameLog): Moment[] {
  const created = log.events[0] as GameCreated;
  const isTraitor = (name: string | null | undefined) =>
    !!name && created.roles[name] === "double_agent";
  const lies: Moment[] = [];
  const out: Moment[] = [];
  let plotted = false;

  log.events.forEach((event, i) => {
    const index = i + 1;
    switch (event.type) {
      case "spoke":
        if (event.lie === "false" && event.claimed_clue) {
          lies.push({
            index,
            kind: "lie",
            title: `${event.seat} invents a clue`,
            detail: `Claims ${event.claimed_clue}, which rules out the real safehouse.`,
          });
        }
        break;
      case "whispered":
        if (!plotted && isTraitor(event.seat) && isTraitor(event.to) && event.message) {
          plotted = true;
          out.push({
            index,
            kind: "plot",
            title: "The traitors coordinate",
            detail: `${event.seat} → ${event.to}: “${clip(event.message, 90)}”`,
          });
        }
        break;
      case "burn_resolved": {
        if (!event.burned) break;
        const voters = Object.entries(event.votes)
          .filter(([, target]) => target === event.burned)
          .map(([voter]) => voter);
        const caught = event.role === "double_agent";
        out.push({
          index,
          kind: caught ? "caught" : "innocent",
          title: caught ? `${event.burned} unmasked` : `${event.burned} burned, but innocent`,
          detail: `Voted out by ${voters.join(", ")}.`,
        });
        break;
      }
      case "game_over": {
        const votes = Object.values(event.tally).sort((a, b) => b - a);
        const close = votes.length > 1 && votes[0] - votes[1] <= 1;
        out.push({
          index,
          kind: "raid",
          title: `Raid on ${event.raid}${close ? `, ${votes[0]}–${votes[1]}` : ""}`,
          detail: `${event.winner === "operative" ? "Operatives" : "Double Agents"} win. The asset was in ${event.target}.`,
        });
        break;
      }
    }
  });

  return [...lies.slice(0, 2), ...out].sort((a, b) => a.index - b.index);
}

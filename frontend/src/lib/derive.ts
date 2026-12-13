// The UI is a pure function of the event log: replay the first `cursor` events and read
// everything off the result. Scrubbing the timeline is just changing `cursor`.
import type {
  BurnResolved,
  BurnVoted,
  GameCreated,
  GameEvent,
  GameLog,
  GameOver,
  Phase,
  RaidVoted,
  Spoke,
  Whispered,
} from "./types";

export interface GameView {
  created: GameCreated;
  cursor: number;
  total: number;
  current: GameEvent;
  round: number;
  phase: Phase | null;
  actors: string[];
  acted: string[];
  burned: string | null;
  burn: BurnResolved | null;
  claims: Record<string, string[]>;
  speeches: Spoke[];
  whispers: Whispered[];
  burnVotes: BurnVoted[];
  raidVotes: RaidVoted[];
  /** Latest suspicion scores from each player's most recent TALK turn. */
  suspicion: Record<string, Record<string, number>>;
  result: GameOver | null;
  /** Who the game is waiting on next. */
  pending: string[];
}

export function derive(log: GameLog, cursor: number): GameView {
  const created = log.events[0] as GameCreated;
  const names = created.seats.map((s) => s.codename);
  const view: GameView = {
    created,
    cursor,
    total: log.events.length,
    current: created,
    round: 0,
    phase: null,
    actors: [],
    acted: [],
    burned: null,
    burn: null,
    claims: Object.fromEntries(names.map((n) => [n, [] as string[]])),
    speeches: [],
    whispers: [],
    burnVotes: [],
    raidVotes: [],
    suspicion: {},
    result: null,
    pending: [],
  };
  const upTo = Math.max(1, Math.min(cursor, log.events.length));
  for (const event of log.events.slice(0, upTo)) {
    view.current = event;
    switch (event.type) {
      case "phase_started":
        view.round = event.round;
        view.phase = event.phase;
        view.actors = event.actors;
        view.acted = [];
        break;
      case "spoke":
        view.speeches.push(event);
        view.acted.push(event.seat);
        if (event.claimed_clue && !view.claims[event.seat].includes(event.claimed_clue)) {
          view.claims[event.seat] = [...view.claims[event.seat], event.claimed_clue];
        }
        if (Object.keys(event.suspicion).length) view.suspicion[event.seat] = event.suspicion;
        break;
      case "whispered":
        view.whispers.push(event);
        view.acted.push(event.seat);
        break;
      case "burn_voted":
        view.burnVotes.push(event);
        view.acted.push(event.seat);
        break;
      case "raid_voted":
        view.raidVotes.push(event);
        view.acted.push(event.seat);
        break;
      case "burn_resolved":
        view.burn = event;
        view.burned = event.burned;
        break;
      case "game_over":
        view.result = event;
        break;
    }
  }
  const remaining = view.actors.filter((a) => !view.acted.includes(a));
  view.pending = view.result ? [] : view.phase === "talk" ? remaining.slice(0, 1) : remaining;
  return view;
}

/** Event indices where a phase starts (for timeline markers). */
export function phaseMarkers(log: GameLog): { index: number; label: string }[] {
  const labels: Record<Phase, string> = { talk: "Talk", whisper: "Whisper", burn: "Burn", raid: "Raid" };
  return log.events.flatMap((event, index) =>
    event.type === "phase_started"
      ? [{ index: index + 1, label: `R${event.round} ${labels[event.phase]}` }]
      : event.type === "game_over"
        ? [{ index: index + 1, label: "Reveal" }]
        : [],
  );
}

/** How long to linger on an event during playback, in ms at 1x speed. */
export function dwell(event: GameEvent | undefined, declassified: boolean): number {
  if (!event) return 800;
  switch (event.type) {
    case "game_created":
      return 2200;
    case "phase_started":
      return 1500;
    case "spoke": {
      const reading = 1400 + event.message.length * 28;
      const thinking = declassified ? Math.min(event.thought.length * 9, 3500) : 0;
      return Math.min(reading + thinking, 9000);
    }
    case "whispered":
      return declassified && event.message ? 1500 + Math.min(event.message.length * 18, 2500) : 900;
    case "burn_voted":
    case "raid_voted":
      return declassified ? 1500 : 800;
    case "burn_resolved":
      return 3200;
    case "action_rejected":
      return 500;
    default:
      return 1000;
  }
}

/** Fraction of an Operative's top-two suspects who really were Double Agents, averaged. */
export function aiDetectionRate(view: GameView): number | null {
  const doubles = new Set(
    Object.entries(view.created.roles)
      .filter(([, role]) => role === "double_agent")
      .map(([name]) => name),
  );
  const rates: number[] = [];
  for (const [seat, scores] of Object.entries(view.suspicion)) {
    if (doubles.has(seat)) continue;
    const top = Object.entries(scores)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 2)
      .map(([name]) => name);
    rates.push(top.filter((name) => doubles.has(name)).length / 2);
  }
  return rates.length ? rates.reduce((a, b) => a + b, 0) / rates.length : null;
}

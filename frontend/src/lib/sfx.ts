// Which sound each game event makes. Sounds never give away more than the screen shows:
// the LIE stamp only sounds when the viewer has declassified the game.
import { sound } from "./sound";
import type { GameEvent } from "./types";

/** Characters per second of the speech typewriter; the typing clicks follow it. */
export const TYPING_CPS = 55;

export interface PlayOptions {
  /** Reached by normal playback (not a jump): type the speech out with clicks. */
  typing: boolean;
  /** Spoilers are visible (declassified or game over). */
  revealed: boolean;
  /** Stereo position of a seat, -1 (left of the table) to 1 (right). */
  panOf: (seat: string | null | undefined) => number;
}

export function playEvent(event: GameEvent | undefined, { typing, revealed, panOf }: PlayOptions) {
  if (!event) return;
  switch (event.type) {
    case "game_created":
      sound.intro();
      break;
    case "phase_started":
      sound.phase(event.phase);
      break;
    case "spoke": {
      const pan = panOf(event.seat);
      if (typing) sound.typing(event.message.length / TYPING_CPS, pan);
      if (event.claimed_clue) {
        sound.claim(pan);
        if (revealed && event.lie) sound.stamp(event.lie === "false", pan);
      }
      break;
    }
    case "whispered":
      if (event.to) sound.whisper(panOf(event.seat));
      break;
    case "burn_voted":
      if (event.target) sound.vote(panOf(event.seat), "burn");
      break;
    case "raid_voted":
      sound.vote(panOf(event.seat), "raid");
      break;
    case "burn_resolved":
      sound.burned(!event.burned ? "none" : event.role === "double_agent" ? "caught" : "innocent");
      break;
    case "action_rejected":
      sound.error();
      break;
    case "game_over":
      sound.win(event.winner === "operative");
      break;
  }
}

// The clue language, ported from backend/src/double_agent/engine/board.py.
import type { Safehouse } from "./types";

export interface Clue {
  trait: "district" | "floors" | "near_river" | "roof_access" | "basement";
  op: "=" | "!=" | ">" | "<";
  value: string;
}

const CLUE_RE = /^(district|floors|near_river|roof_access|basement)(!=|=|>|<)(\w+)$/;

export function parseClue(id: string): Clue {
  const match = CLUE_RE.exec(id);
  if (!match) throw new Error(`not a clue: ${id}`);
  return { trait: match[1] as Clue["trait"], op: match[2] as Clue["op"], value: match[3] };
}

export function matches(id: string, house: Safehouse): boolean {
  const clue = parseClue(id);
  switch (clue.trait) {
    case "district": {
      const same = house.district === clue.value;
      return clue.op === "=" ? same : !same;
    }
    case "floors": {
      const n = Number(clue.value);
      return clue.op === ">" ? house.floors > n : house.floors < n;
    }
    default:
      return house[clue.trait] === (clue.value === "yes");
  }
}

/** Plain English, read after "the asset": "has more than 3 floors". */
export function describe(id: string): string {
  const clue = parseClue(id);
  const yes = clue.value === "yes";
  switch (clue.trait) {
    case "district":
      return `is ${clue.op === "=" ? "" : "not "}in the ${clue.value} district`;
    case "floors": {
      const unit = clue.value === "1" ? "floor" : "floors";
      return `has ${clue.op === ">" ? "more" : "fewer"} than ${clue.value} ${unit}`;
    }
    case "near_river":
      return yes ? "is near the river" : "is not near the river";
    case "roof_access":
      return yes ? "has roof access" : "has no roof access";
    default:
      return yes ? "has a basement" : "has no basement";
  }
}

/** Short label for chips: "floors > 3", "≠ East", "no roof". */
export function shortLabel(id: string): string {
  const clue = parseClue(id);
  const yes = clue.value === "yes";
  switch (clue.trait) {
    case "district":
      return clue.op === "=" ? clue.value : `not ${clue.value}`;
    case "floors":
      return `floors ${clue.op} ${clue.value}`;
    case "near_river":
      return yes ? "by the river" : "not by river";
    case "roof_access":
      return yes ? "roof access" : "no roof";
    default:
      return yes ? "basement" : "no basement";
  }
}

// Mirrors the Pydantic events in backend/src/double_agent/engine/events.py.

export type Role = "operative" | "double_agent";
export type Phase = "talk" | "whisper" | "burn" | "raid";
export type District = "North" | "South" | "East" | "West";

export interface Safehouse {
  name: string;
  district: District;
  floors: number;
  near_river: boolean;
  roof_access: boolean;
  basement: boolean;
}

export interface SeatInfo {
  codename: string;
  model: string;
  kind: "llm" | "bot" | "human";
}

export interface ActionMeta {
  model?: string | null;
  latency_ms?: number | null;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  generation_ms?: number | null;
  attempts: number;
  fallback: boolean;
}

export interface GameCreated {
  type: "game_created";
  game_id: string;
  seed: number;
  board: Safehouse[];
  seats: SeatInfo[];
  roles: Record<string, Role>;
  target: string;
  hands: Record<string, string[]>;
}

export interface PhaseStarted {
  type: "phase_started";
  round: number;
  phase: Phase;
  actors: string[];
}

interface ActionBase {
  round: number;
  seat: string;
  thought: string;
  meta: ActionMeta;
}

export interface Spoke extends ActionBase {
  type: "spoke";
  message: string;
  claimed_clue: string | null;
  lie: "safe" | "false" | null;
  suspicion: Record<string, number>;
}

export interface Whispered extends ActionBase {
  type: "whispered";
  to: string | null;
  message: string;
}

export interface BurnVoted extends ActionBase {
  type: "burn_voted";
  target: string | null;
}

export interface RaidVoted extends ActionBase {
  type: "raid_voted";
  safehouse: string;
}

export interface BurnResolved {
  type: "burn_resolved";
  round: number;
  burned: string | null;
  role: Role | null;
  votes: Record<string, string | null>;
  tally: Record<string, number>;
}

export interface ActionRejected {
  type: "action_rejected";
  round: number;
  phase: Phase;
  seat: string;
  attempt: number;
  errors: string[];
  meta: ActionMeta;
}

export interface GameOver {
  type: "game_over";
  raid: string;
  target: string;
  winner: Role;
  tally: Record<string, number>;
  tie_break: boolean;
}

export type GameEvent =
  | GameCreated
  | PhaseStarted
  | Spoke
  | Whispered
  | BurnVoted
  | BurnResolved
  | RaidVoted
  | ActionRejected
  | GameOver;

export type ActionEvent = Spoke | Whispered | BurnVoted | RaidVoted;

export interface SeatSummary {
  codename: string;
  model: string;
  role: Role;
  claims: number;
  lies: number;
  safe_lies: number;
  detective: number | null;
  rejected: number;
  fallbacks: number;
  calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  avg_latency_ms: number | null;
  tokens_per_second: number | null;
}

export interface GameLog {
  version: number;
  game_id: string;
  created_at: string;
  seed: number;
  seats: SeatInfo[];
  winner: Role | null;
  summary: SeatSummary[];
  events: GameEvent[];
}

export interface Rating {
  mu: number;
  sigma: number;
  ordinal: number;
}

export interface RoleRecord {
  seats: number;
  wins: number;
  win_rate: number | null;
}

export interface ModelStats {
  model: string;
  games: number;
  seats: number;
  score: number;
  detective_rating: Rating;
  liar_rating: Rating;
  operative: RoleRecord;
  double_agent: RoleRecord;
  lies: number;
  false_lies: number;
  safe_lies: number;
  caught: number;
  raid_accuracy: number | null;
  burn_accuracy: number | null;
  detective: number | null;
  calls: number;
  rejected: number;
  rule_break_rate: number | null;
  tokens_per_call: number | null;
  tokens_per_second: number | null;
}

export interface Leaderboard {
  generated_at: string;
  games: number;
  operative_wins: number;
  double_agent_wins: number;
  models: ModelStats[];
}

export interface GameIndexEntry {
  id: string;
  file: string;
  created_at: string;
  winner: Role | null;
  models: string[];
  headline: string;
  drama?: number;
  burned?: string | null;
  burned_traitor?: boolean;
  raid?: string | null;
  target?: string | null;
  false_lies?: number;
}

"""Everything that happens in a game is one of these events.

The event log is the single source of truth: game state, live streaming, replays and the
frontend are all built by folding over it.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, TypeAdapter

from .board import Safehouse
from .types import Phase, Role, SeatInfo


class ActionMeta(BaseModel):
    """How a move was produced: model, latency and token usage."""

    model: str | None = None
    latency_ms: int | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    generation_ms: int | None = None  # time the model spent generating (excludes queueing)
    attempts: int = 1
    fallback: bool = False


class GameCreated(BaseModel):
    type: Literal["game_created"] = "game_created"
    game_id: str
    seed: int
    board: list[Safehouse]
    seats: list[SeatInfo]
    # Hidden information. Players only ever see it through views.observe().
    roles: dict[str, Role]
    target: str
    hands: dict[str, list[str]]


class PhaseStarted(BaseModel):
    type: Literal["phase_started"] = "phase_started"
    round: int
    phase: Phase
    actors: list[str]  # speaking order for TALK, everyone acting for the other phases


class Spoke(BaseModel):
    type: Literal["spoke"] = "spoke"
    round: int
    seat: str
    message: str
    claimed_clue: str | None = None
    # Spectator-only fact check. "safe": the claim is invented but true about the real
    # safehouse. "false": the claim rules the real safehouse out.
    lie: Literal["safe", "false"] | None = None
    thought: str = ""
    suspicion: dict[str, int] = {}
    meta: ActionMeta = Field(default_factory=ActionMeta)


class Whispered(BaseModel):
    type: Literal["whispered"] = "whispered"
    round: int
    seat: str
    to: str | None
    message: str = ""
    thought: str = ""
    meta: ActionMeta = Field(default_factory=ActionMeta)


class BurnVoted(BaseModel):
    type: Literal["burn_voted"] = "burn_voted"
    round: int
    seat: str
    target: str | None
    thought: str = ""
    meta: ActionMeta = Field(default_factory=ActionMeta)


class BurnResolved(BaseModel):
    type: Literal["burn_resolved"] = "burn_resolved"
    round: int
    burned: str | None
    role: Role | None
    votes: dict[str, str | None]
    tally: dict[str, int]


class RaidVoted(BaseModel):
    type: Literal["raid_voted"] = "raid_voted"
    round: int
    seat: str
    safehouse: str
    thought: str = ""
    meta: ActionMeta = Field(default_factory=ActionMeta)


class ActionRejected(BaseModel):
    """A proposed move failed validation; the player is asked again."""

    type: Literal["action_rejected"] = "action_rejected"
    round: int
    phase: Phase
    seat: str
    attempt: int
    errors: list[str]
    meta: ActionMeta = Field(default_factory=ActionMeta)


class GameOver(BaseModel):
    type: Literal["game_over"] = "game_over"
    raid: str
    target: str
    winner: Role
    tally: dict[str, int]
    tie_break: bool = False


Event = Annotated[
    GameCreated
    | PhaseStarted
    | Spoke
    | Whispered
    | BurnVoted
    | BurnResolved
    | RaidVoted
    | ActionRejected
    | GameOver,
    Field(discriminator="type"),
]
ActionEvent = Spoke | Whispered | BurnVoted | RaidVoted

EVENT_ADAPTER: TypeAdapter[Event] = TypeAdapter(Event)


def parse_event(data: dict[str, Any]) -> Event:
    return EVENT_ADAPTER.validate_python(data)


def dump_event(event: Event) -> dict[str, Any]:
    return event.model_dump(mode="json")


def phase_of(event: ActionEvent) -> Phase:
    return {
        "spoke": Phase.TALK,
        "whispered": Phase.WHISPER,
        "burn_voted": Phase.BURN,
        "raid_voted": Phase.RAID,
    }[event.type]

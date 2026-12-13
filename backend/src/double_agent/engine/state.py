"""Game state is never edited directly: it is rebuilt by applying events in order."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import cached_property

from .board import Clue, Safehouse
from .events import (
    ActionEvent,
    ActionRejected,
    BurnResolved,
    BurnVoted,
    Event,
    GameCreated,
    GameOver,
    PhaseStarted,
    RaidVoted,
    Spoke,
    Whispered,
)
from .types import Phase, Role, SeatInfo


@dataclass
class GameState:
    created: GameCreated
    step: int = -1
    round: int = 0
    phase: Phase | None = None
    actors: list[str] = field(default_factory=list)
    acted: list[str] = field(default_factory=list)
    burned: str | None = None
    burn: BurnResolved | None = None
    claims: dict[str, list[str]] = field(default_factory=dict)
    speeches: list[Spoke] = field(default_factory=list)
    whispers: list[Whispered] = field(default_factory=list)
    burn_votes: dict[str, str | None] = field(default_factory=dict)
    raid_votes: dict[str, str] = field(default_factory=dict)
    actions: list[ActionEvent] = field(default_factory=list)
    rejections: list[ActionRejected] = field(default_factory=list)
    result: GameOver | None = None
    events: list[Event] = field(default_factory=list)

    # --- convenient read-only views of the setup -------------------------------------------
    @property
    def game_id(self) -> str:
        return self.created.game_id

    @property
    def seed(self) -> int:
        return self.created.seed

    @property
    def board(self) -> list[Safehouse]:
        return self.created.board

    @property
    def seats(self) -> list[SeatInfo]:
        return self.created.seats

    @property
    def roles(self) -> dict[str, Role]:
        return self.created.roles

    @property
    def target(self) -> str:
        return self.created.target

    @cached_property
    def codenames(self) -> list[str]:
        return [seat.codename for seat in self.seats]

    @property
    def living(self) -> list[str]:
        return [name for name in self.codenames if name != self.burned]

    @property
    def finished(self) -> bool:
        return self.result is not None

    def house(self, name: str) -> Safehouse:
        return next(house for house in self.board if house.name == name)

    def hand(self, seat: str) -> list[Clue]:
        return [Clue.parse(clue) for clue in self.created.hands.get(seat, [])]

    def seat_info(self, seat: str) -> SeatInfo:
        return next(info for info in self.seats if info.codename == seat)


def apply(state: GameState | None, event: Event) -> GameState:
    """Apply one event. Mutates and returns ``state`` (a new state for ``game_created``)."""
    if isinstance(event, GameCreated):
        if state is not None:
            raise ValueError("game_created must be the first event")
        new = GameState(created=event)
        new.claims = {seat.codename: [] for seat in event.seats}
        new.events.append(event)
        return new
    if state is None:
        raise ValueError("the first event must be game_created")

    state.events.append(event)
    match event:
        case PhaseStarted():
            state.step += 1
            state.round = event.round
            state.phase = event.phase
            state.actors = list(event.actors)
            state.acted = []
        case Spoke():
            state.speeches.append(event)
            claims = state.claims[event.seat]
            if event.claimed_clue and event.claimed_clue not in claims:
                claims.append(event.claimed_clue)
            _acted(state, event)
        case Whispered():
            state.whispers.append(event)
            _acted(state, event)
        case BurnVoted():
            state.burn_votes[event.seat] = event.target
            _acted(state, event)
        case RaidVoted():
            state.raid_votes[event.seat] = event.safehouse
            _acted(state, event)
        case BurnResolved():
            state.burn = event
            state.burned = event.burned
        case ActionRejected():
            state.rejections.append(event)
        case GameOver():
            state.result = event
    return state


def _acted(state: GameState, event: ActionEvent) -> None:
    state.acted.append(event.seat)
    state.actions.append(event)


def replay(events: Iterable[Event]) -> GameState:
    state: GameState | None = None
    for event in events:
        state = apply(state, event)
    if state is None:
        raise ValueError("no events to replay")
    return state

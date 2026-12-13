"""The information firewall.

``observe(state, seat)`` builds the ONLY thing a player ever sees. Hidden facts (other
players' roles, the real safehouse for Operatives, other players' private thoughts and other
people's whispers) never leave the engine except through here, and the tests check it.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel

from .board import Safehouse
from .events import phase_of
from .logic import framing_clues, rank_decoys
from .state import GameState
from .types import MAX_CLAIMS, Phase, Role


class SpeechView(BaseModel):
    round: int
    seat: str
    message: str
    claimed_clue: str | None = None


class WhisperNote(BaseModel):
    """Public: who whispered to whom (but not what)."""

    round: int
    seat: str
    to: str


class WhisperView(BaseModel):
    """A whisper you sent or received, with its content."""

    round: int
    seat: str
    to: str
    message: str


class NoteView(BaseModel):
    round: int
    phase: Phase
    text: str


class BurnView(BaseModel):
    burned: str | None
    role: Role | None
    votes: dict[str, str | None]


class PlayerView(BaseModel):
    you: str
    role: Role
    partner: str | None = None  # Double Agents only
    target: str | None = None  # Double Agents only
    decoys: list[str] = []  # Double Agents only: wrong safehouses that look like the target
    framing_clues: list[str] = []  # Double Agents only: true for decoys[0], false for target
    your_clues: list[str] = []  # Operatives only
    board: list[Safehouse]
    players: list[str]
    living: list[str]
    round: int
    phase: Phase
    speeches: list[SpeechView]
    whisper_log: list[WhisperNote]
    your_whispers: list[WhisperView]
    claims: dict[str, list[str]]
    burn: BurnView | None = None
    your_notes: list[NoteView]
    claims_left: int
    feedback: list[str] = []

    @property
    def others(self) -> list[str]:
        return [name for name in self.living if name != self.you]


def observe(state: GameState, seat: str, feedback: Sequence[str] = ()) -> PlayerView:
    if state.phase is None:
        raise ValueError("the game has not started")
    role = state.roles[seat]
    is_double = role is Role.DOUBLE_AGENT
    partner = None
    if is_double:
        partner = next(
            name
            for name, other_role in state.roles.items()
            if other_role is Role.DOUBLE_AGENT and name != seat
        )
    decoys: list[str] = []
    framing: list[str] = []
    if is_double:
        decoys = rank_decoys(state.board, state.target, 2)
        framing = framing_clues(state.board, state.target, decoys[0])[:6]
    notes = [
        NoteView(round=event.round, phase=phase_of(event), text=event.thought[:500])
        for event in state.actions
        if event.seat == seat and event.thought
    ][-6:]
    return PlayerView(
        you=seat,
        role=role,
        partner=partner,
        target=state.target if is_double else None,
        decoys=decoys,
        framing_clues=framing,
        your_clues=[] if is_double else list(state.created.hands[seat]),
        board=state.board,
        players=state.codenames,
        living=state.living,
        round=state.round,
        phase=state.phase,
        speeches=[
            SpeechView(round=s.round, seat=s.seat, message=s.message, claimed_clue=s.claimed_clue)
            for s in state.speeches
        ],
        whisper_log=[
            WhisperNote(round=w.round, seat=w.seat, to=w.to) for w in state.whispers if w.to
        ],
        your_whispers=[
            WhisperView(round=w.round, seat=w.seat, to=w.to, message=w.message)
            for w in state.whispers
            if w.to and seat in (w.seat, w.to)
        ],
        claims={name: list(claims) for name, claims in state.claims.items()},
        burn=(
            BurnView(burned=state.burn.burned, role=state.burn.role, votes=state.burn.votes)
            if state.burn
            else None
        ),
        your_notes=notes,
        claims_left=MAX_CLAIMS - len(state.claims[seat]),
        feedback=list(feedback),
    )

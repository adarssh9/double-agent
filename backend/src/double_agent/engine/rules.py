"""The rules: game setup, turn order, legality checks and vote resolution.

Players only *propose* moves. The rules decide whether a move is legal and turn it into an
event. Nothing here calls a model, so every rule is deterministic and unit-testable.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Sequence

from .actions import PHASE_ACTION, Action, BurnAction, RaidAction, TalkAction, WhisperAction
from .board import Clue
from .events import (
    ActionEvent,
    ActionMeta,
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
from .puzzle import generate_puzzle
from .state import GameState
from .types import BURN_MIN_VOTES, MAX_CLAIMS, N_DOUBLES, N_PLAYERS, SCHEDULE, Phase, Role, SeatInfo


def new_game(seed: int, seats: Sequence[SeatInfo], game_id: str) -> GameCreated:
    """Deal a new game. The same seed always gives the same board, roles and clues."""
    names = [seat.codename for seat in seats]
    if len(names) != N_PLAYERS:
        raise ValueError(f"a game needs exactly {N_PLAYERS} seats")
    if len(set(names)) != len(names):
        raise ValueError("codenames must be unique")
    rng = random.Random(seed)
    puzzle = generate_puzzle(rng)
    doubles = set(rng.sample(names, N_DOUBLES))
    roles = {name: Role.DOUBLE_AGENT if name in doubles else Role.OPERATIVE for name in names}
    hands_left = iter(puzzle.hands)
    hands = {
        name: [clue.id for clue in next(hands_left)] if roles[name] is Role.OPERATIVE else []
        for name in names
    }
    return GameCreated(
        game_id=game_id,
        seed=seed,
        board=puzzle.board,
        seats=list(seats),
        roles=roles,
        target=puzzle.target,
        hands=hands,
    )


# --- turn order ------------------------------------------------------------------------------


def talk_order(state: GameState, round_: int) -> list[str]:
    """Speaking order rotates every round so nobody always speaks first."""
    names = state.codenames
    start = (state.seed + round_ - 1) % len(names)
    rotated = names[start:] + names[:start]
    return [name for name in rotated if name in state.living]


def phase_complete(state: GameState) -> bool:
    return state.phase is not None and set(state.actors) <= set(state.acted)


def pending_actors(state: GameState) -> list[str]:
    """Who must act now: one speaker at a time in TALK, everyone at once otherwise."""
    if state.finished or state.phase is None:
        return []
    remaining = [name for name in state.actors if name not in state.acted]
    return remaining[:1] if state.phase is Phase.TALK else remaining


def next_event(state: GameState) -> Event | None:
    """The next event the game itself produces, or None if a player has to act first."""
    if state.finished:
        return None
    if state.phase is not None and not phase_complete(state):
        return None
    if state.phase is Phase.BURN and state.burn is None:
        return resolve_burn(state)
    if state.phase is Phase.RAID:
        return resolve_raid(state)
    round_, phase = SCHEDULE[state.step + 1]
    actors = talk_order(state, round_) if phase is Phase.TALK else list(state.living)
    return PhaseStarted(round=round_, phase=phase, actors=actors)


# --- resolution ------------------------------------------------------------------------------


def resolve_burn(state: GameState) -> BurnResolved:
    tally = Counter(target for target in state.burn_votes.values() if target)
    burned: str | None = None
    ranked = tally.most_common()
    if ranked and ranked[0][1] >= BURN_MIN_VOTES:
        tied = len(ranked) > 1 and ranked[1][1] == ranked[0][1]
        burned = None if tied else ranked[0][0]
    return BurnResolved(
        round=state.round,
        burned=burned,
        role=state.roles[burned] if burned else None,
        votes=dict(state.burn_votes),
        tally=dict(tally),
    )


def resolve_raid(state: GameState) -> GameOver:
    tally = Counter(state.raid_votes.values())
    best = max(tally.values())
    tied = sorted(house for house, votes in tally.items() if votes == best)
    raid = random.Random(f"{state.seed}:raid").choice(tied) if len(tied) > 1 else tied[0]
    winner = Role.OPERATIVE if raid == state.target else Role.DOUBLE_AGENT
    return GameOver(
        raid=raid, target=state.target, winner=winner, tally=dict(tally), tie_break=len(tied) > 1
    )


# --- legality --------------------------------------------------------------------------------


def _canonical(name: str | None, allowed: Sequence[str]) -> str | None:
    if name is None:
        return None
    lookup = {option.lower(): option for option in allowed}
    return lookup.get(name.strip().lower())


def check_action(state: GameState, seat: str, action: Action) -> tuple[Action, list[str]]:
    """Return the action with names normalised, plus a list of problems (empty = legal)."""
    if state.phase is None or seat not in pending_actors(state):
        return action, [f"It is not {seat}'s turn to act."]
    expected = PHASE_ACTION[state.phase]
    if not isinstance(action, expected):
        return action, [f"Expected a {state.phase.value} move."]

    others = [name for name in state.living if name != seat]
    errors: list[str] = []
    match action:
        case TalkAction():
            claim = action.claimed_clue
            mine = state.claims[seat]
            if claim in mine:
                claim = None  # repeating your own claim is fine, it just adds nothing
            elif claim and len(mine) >= MAX_CLAIMS:
                errors.append(
                    f"You already claimed {MAX_CLAIMS} clues ({', '.join(mine)}). "
                    "Set claimed_clue to null."
                )
            suspicion: dict[str, int] = {}
            for name, score in action.suspicion.items():
                canonical = _canonical(name, others)
                if canonical:
                    suspicion[canonical] = score
            for name in others:
                suspicion.setdefault(name, 5)
            action = action.model_copy(update={"claimed_clue": claim, "suspicion": suspicion})
        case WhisperAction():
            if action.to is not None:
                to = _canonical(action.to, others)
                if to is None:
                    errors.append(
                        f"{action.to!r} is not another player still in the game. "
                        f"Choose one of {', '.join(others)}, or null."
                    )
                elif not action.message:
                    errors.append("Your whisper has no message.")
                else:
                    action = action.model_copy(update={"to": to})
        case BurnAction():
            if action.burn is not None:
                target = _canonical(action.burn, others)
                if target is None:
                    errors.append(
                        f"{action.burn!r} is not another player still in the game. "
                        f"Choose one of {', '.join(others)}, or null to abstain."
                    )
                else:
                    action = action.model_copy(update={"burn": target})
        case RaidAction():
            names = [house.name for house in state.board]
            house = _canonical(action.safehouse, names)
            if house is None:
                errors.append(
                    f"{action.safehouse!r} is not on the board. Choose one of {', '.join(names)}."
                )
            else:
                action = action.model_copy(update={"safehouse": house})
    return action, errors


def classify_claim(state: GameState, seat: str, claim: str | None) -> str | None:
    """Spectator fact check: None (honest or no claim), 'safe' or 'false' lie."""
    if claim is None or claim in state.created.hands.get(seat, []):
        return None
    return "safe" if Clue.parse(claim).matches(state.house(state.target)) else "false"


def to_event(state: GameState, seat: str, action: Action, meta: ActionMeta) -> ActionEvent:
    """Turn a legal action into its event."""
    common = {"round": state.round, "seat": seat, "thought": action.private_thought, "meta": meta}
    match action:
        case TalkAction():
            return Spoke(
                **common,
                message=action.public_message,
                claimed_clue=action.claimed_clue,
                lie=classify_claim(state, seat, action.claimed_clue),  # type: ignore[arg-type]
                suspicion=action.suspicion,
            )
        case WhisperAction():
            return Whispered(**common, to=action.to, message=action.message if action.to else "")
        case BurnAction():
            return BurnVoted(**common, target=action.burn)
        case RaidAction():
            return RaidVoted(**common, safehouse=action.safehouse)
    raise TypeError(f"unknown action {action!r}")


def fallback_action(state: GameState, seat: str) -> Action:
    """What a player 'does' if it keeps proposing illegal moves: nothing useful."""
    match state.phase:
        case Phase.TALK:
            return TalkAction(public_message="(says nothing)")
        case Phase.WHISPER:
            return WhisperAction(to=None)
        case Phase.BURN:
            return BurnAction(burn=None)
        case _:
            rng = random.Random(f"{state.seed}:{seat}:fallback")
            return RaidAction(safehouse=rng.choice(state.board).name)

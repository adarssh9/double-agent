"""Deduction helpers: who could be lying, and what each theory implies.

Used by the scripted bots, the post-game analysis and (later) the spectator logic panel.
LLM players never get these answers: reasoning it out is their job.
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from .board import ALL_CLUES, Clue, Safehouse, candidates
from .types import N_DOUBLES


@dataclass(frozen=True)
class Theory:
    """'If these two are the Double Agents, the asset is in one of these safehouses.'"""

    doubles: frozenset[str]
    candidates: tuple[str, ...]


def theories(
    board: Sequence[Safehouse],
    claims: Mapping[str, Sequence[str]],
    players: Sequence[str],
    *,
    known_true: Iterable[Clue] = (),
    known_operatives: Iterable[str] = (),
    known_doubles: Iterable[str] = (),
    n_doubles: int = N_DOUBLES,
) -> list[Theory]:
    """Every pair of suspects whose removal leaves the remaining claims consistent."""
    known_true = list(known_true)
    cleared = set(known_operatives)
    exposed = set(known_doubles)
    pool = sorted(name for name in players if name not in cleared)
    out: list[Theory] = []
    for combo in itertools.combinations(pool, n_doubles):
        doubles = frozenset(combo)
        if not exposed <= doubles:
            continue
        trusted = known_true + [
            Clue.parse(clue)
            for name, said in claims.items()
            if name not in doubles
            for clue in said
        ]
        fits = candidates(board, trusted)
        if fits:
            out.append(Theory(doubles, tuple(house.name for house in fits)))
    return out


def suspicion_scores(found: Sequence[Theory], others: Sequence[str]) -> dict[str, int]:
    """0-10 per player: the share of consistent theories in which they are a Double Agent."""
    if not found:
        return {name: 5 for name in others}
    return {
        name: round(10 * sum(name in theory.doubles for theory in found) / len(found))
        for name in others
    }


def best_guess(found: Sequence[Theory]) -> str | None:
    """The safehouse that the consistent theories point to most strongly."""
    weight: dict[str, float] = defaultdict(float)
    for theory in found:
        for house in theory.candidates:
            weight[house] += 1 / len(theory.candidates)
    if not weight:
        return None
    return max(sorted(weight), key=lambda house: weight[house])


def rank_decoys(board: Sequence[Safehouse], target: str, n: int = 2) -> list[str]:
    """The wrong safehouses that look most like the real one: a Double Agent's best lures."""
    real = next(house for house in board if house.name == target)

    def overlap(house: Safehouse) -> int:
        return sum(clue.matches(real) and clue.matches(house) for clue in ALL_CLUES)

    others = [house for house in board if house.name != target]
    ranked = sorted(others, key=lambda house: (-overlap(house), house.name))
    return [house.name for house in ranked[:n]]


def pick_decoy(board: Sequence[Safehouse], target: str) -> str:
    return rank_decoys(board, target, 1)[0]


def framing_clues(board: Sequence[Safehouse], target: str, decoy: str) -> list[str]:
    """Clues that are true for the decoy but rule out the real safehouse."""
    real = next(house for house in board if house.name == target)
    fake = next(house for house in board if house.name == decoy)
    return [clue.id for clue in ALL_CLUES if clue.matches(fake) and not clue.matches(real)]


def distrust_table(
    board: Sequence[Safehouse], claims: Mapping[str, Sequence[str]]
) -> dict[str, list[str]]:
    """Spectator view: 'if you ignore X's claims, the asset could be in ...'."""
    table = {
        "(trust everyone)": [
            h.name for h in candidates(board, [Clue.parse(c) for s in claims.values() for c in s])
        ]
    }
    for name in claims:
        kept = [Clue.parse(c) for other, said in claims.items() if other != name for c in said]
        table[name] = [house.name for house in candidates(board, kept)]
    return table

"""Generates a fair puzzle: a board, a hidden safehouse and the Operatives' clue hands."""

from __future__ import annotations

import random
from collections.abc import Sequence

from pydantic import BaseModel

from .board import ALL_CLUES, Clue, Safehouse, candidates, generate_board
from .types import CLUES_PER_OPERATIVE, N_DOUBLES, N_PLAYERS


class Puzzle(BaseModel):
    board: list[Safehouse]
    target: str
    hands: list[list[Clue]]


def check_hands(
    board: Sequence[Safehouse], target: str, hands: Sequence[Sequence[Clue]], *, strict: bool
) -> bool:
    """The rules a puzzle must follow (readable reference version, used by the tests).

    * All clues together point to exactly the target.
    * No Operative can solve it alone (every hand leaves at least 3 safehouses).
    * Each hand uses two different traits.
    * strict: every hand is needed (drop any one hand and the answer is ambiguous).
    """
    everything = [clue for hand in hands for clue in hand]
    if [house.name for house in candidates(board, everything)] != [target]:
        return False
    for hand in hands:
        if len({clue.trait for clue in hand}) < len(hand):
            return False
        if len(candidates(board, hand)) < 3:
            return False
    if strict:
        for skip in range(len(hands)):
            rest = [clue for i, hand in enumerate(hands) if i != skip for clue in hand]
            if len(candidates(board, rest)) < 2:
                return False
    return True


def _fast_check(
    masks: Sequence[int],
    traits: Sequence[str],
    target_bit: int,
    n_hands: int,
    per_hand: int,
    *,
    strict: bool,
) -> bool:
    """Same rules as :func:`check_hands`, on bitmasks (bit i = safehouse i fits the clue)."""
    hand_masks: list[int] = []
    for h in range(n_hands):
        idx = range(h * per_hand, (h + 1) * per_hand)
        if len({traits[i] for i in idx}) < per_hand:
            return False
        mask = -1
        for i in idx:
            mask &= masks[i]
        if mask.bit_count() < 3:
            return False
        hand_masks.append(mask)
    total = -1
    for mask in hand_masks:
        total &= mask
    if total != target_bit:
        return False
    if strict:
        for skip in range(n_hands):
            rest = -1
            for h, mask in enumerate(hand_masks):
                if h != skip:
                    rest &= mask
            if rest.bit_count() < 2:
                return False
    return True


def generate_puzzle(
    rng: random.Random,
    *,
    n_hands: int = N_PLAYERS - N_DOUBLES,
    per_hand: int = CLUES_PER_OPERATIVE,
    boards: int = 400,
    tries_per_board: int = 300,
) -> Puzzle:
    needed = n_hands * per_hand
    for board_try in range(boards):
        strict = board_try < boards * 3 // 4
        board = generate_board(rng)
        target_index = rng.randrange(len(board))
        target = board[target_index]
        # Clues that are true about the target and rule out at least two other safehouses.
        useful = [
            clue
            for clue in ALL_CLUES
            if clue.matches(target) and sum(not clue.matches(h) for h in board) >= 2
        ]
        if len(useful) < needed:
            continue
        masks = [sum(1 << i for i, h in enumerate(board) if clue.matches(h)) for clue in useful]
        traits = [clue.trait for clue in useful]
        for _ in range(tries_per_board):
            order = rng.sample(range(len(useful)), needed)
            if _fast_check(
                [masks[i] for i in order],
                [traits[i] for i in order],
                1 << target_index,
                n_hands,
                per_hand,
                strict=strict,
            ):
                picked = [useful[i] for i in order]
                hands = [
                    sorted(picked[h * per_hand : (h + 1) * per_hand], key=lambda c: c.id)
                    for h in range(n_hands)
                ]
                return Puzzle(board=board, target=target.name, hands=hands)
    raise RuntimeError("could not generate a puzzle; this should never happen")

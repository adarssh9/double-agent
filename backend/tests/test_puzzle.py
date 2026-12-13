import random

from hypothesis import given, settings
from hypothesis import strategies as st

from double_agent.engine.board import candidates
from double_agent.engine.puzzle import check_hands, generate_puzzle


@settings(max_examples=60, deadline=None)
@given(st.integers(min_value=0, max_value=2**31))
def test_every_puzzle_is_fair(seed: int) -> None:
    puzzle = generate_puzzle(random.Random(seed))
    target = next(house for house in puzzle.board if house.name == puzzle.target)
    assert len(puzzle.board) == 12
    assert len({house.name for house in puzzle.board}) == 12
    assert len(puzzle.hands) == 4
    assert all(len(hand) == 2 for hand in puzzle.hands)
    every_clue = [clue for hand in puzzle.hands for clue in hand]
    # Every Operative clue is true, together they solve it, and nobody can solve it alone.
    assert all(clue.matches(target) for clue in every_clue)
    assert [house.name for house in candidates(puzzle.board, every_clue)] == [puzzle.target]
    assert check_hands(puzzle.board, puzzle.target, puzzle.hands, strict=False)


def test_same_seed_same_puzzle() -> None:
    assert generate_puzzle(random.Random(42)) == generate_puzzle(random.Random(42))

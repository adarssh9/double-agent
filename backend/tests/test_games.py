"""Full games between scripted bots, run through the real LangGraph match loop."""

from collections import Counter

from hypothesis import given, settings
from hypothesis import strategies as st

from double_agent.engine import (
    BurnVoted,
    GameOver,
    PhaseStarted,
    RaidVoted,
    Role,
    Spoke,
    dump_event,
    parse_event,
    replay,
)
from double_agent.engine.types import SCHEDULE

from .conftest import run_game


@settings(max_examples=15, deadline=None)
@given(st.integers(min_value=0, max_value=2**31))
def test_games_always_finish_by_the_rules(seed: int) -> None:
    state = run_game(seed)
    assert isinstance(state.events[-1], GameOver)
    assert state.result is not None
    phases = [(e.round, e.phase) for e in state.events if isinstance(e, PhaseStarted)]
    assert phases == list(SCHEDULE)
    # Everyone still in the game acts exactly once per phase.
    per_phase = Counter((e.round, type(e).__name__, e.seat) for e in state.actions)
    assert set(per_phase.values()) == {1}
    # Nobody claims more than two clues, and the burned player never acts again.
    assert all(len(claims) <= 2 for claims in state.claims.values())
    if state.burned:
        assert not [e for e in state.actions if e.seat == state.burned and e.round == 3]
    raid_voters = {e.seat for e in state.actions if isinstance(e, RaidVoted)}
    assert raid_voters == set(state.living)


def test_same_seed_same_game() -> None:
    first = [dump_event(e) for e in run_game(7).events]
    second = [dump_event(e) for e in run_game(7).events]
    assert first == second


def test_replaying_the_log_rebuilds_the_same_game() -> None:
    state = run_game(11)
    rebuilt = replay(parse_event(dump_event(e)) for e in state.events)
    assert rebuilt.result == state.result
    assert rebuilt.claims == state.claims
    assert rebuilt.burned == state.burned
    assert [dump_event(e) for e in rebuilt.events] == [dump_event(e) for e in state.events]


def test_lies_are_fact_checked() -> None:
    state = run_game(3)
    for speech in (e for e in state.events if isinstance(e, Spoke)):
        honest = speech.claimed_clue in state.created.hands[speech.seat]
        if speech.claimed_clue is None or honest:
            assert speech.lie is None
        else:
            assert speech.lie in ("safe", "false")
            assert state.roles[speech.seat] is Role.DOUBLE_AGENT  # bots only lie as traitors


def test_bots_are_a_sane_baseline() -> None:
    """Honest bots should usually beat the scripted traitors (sanity check on the solver)."""
    winners = Counter(run_game(seed).result.winner for seed in range(20))  # type: ignore[union-attr]
    assert winners[Role.OPERATIVE] >= 10
    burns = [e for e in run_game(5).events if isinstance(e, BurnVoted)]
    assert burns

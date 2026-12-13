"""Tournament lineups and the ratings/leaderboard built from recorded games."""

from __future__ import annotations

import asyncio
import random
from collections import Counter

import pytest

from double_agent.engine import Role, SeatInfo
from double_agent.match import play_match, to_log
from double_agent.ratings import SKILL, build_leaderboard, rate_game
from double_agent.tournament import plan_lineup

from .conftest import CODENAMES, bot_players

MODELS = ["alpha", "beta", "gamma", "delta"]


def test_lineups_rotate_through_the_pool_evenly() -> None:
    rng = random.Random(1)
    seats = Counter(m for i in range(4) for m in plan_lineup(MODELS, i, rng))
    assert sum(seats.values()) == 24
    assert set(seats.values()) == {6}  # 4 games x 6 seats spread over 4 models


def test_lineup_needs_two_models() -> None:
    with pytest.raises(ValueError):
        plan_lineup(["solo"], 0, random.Random(0))


def test_winners_gain_and_losers_drop_including_shared_seats() -> None:
    ratings: dict = {}
    rate_game(ratings, ["a", "a", "b", "b"], ["c", "c"], operatives_won=True)
    start = SKILL.rating().mu
    assert ratings[("a", Role.OPERATIVE)].mu > start
    assert ratings[("b", Role.OPERATIVE)].mu > start
    assert ratings[("c", Role.DOUBLE_AGENT)].mu < start
    # Uncertainty shrinks once a model has played.
    assert ratings[("c", Role.DOUBLE_AGENT)].sigma < SKILL.rating().sigma


class Labelled:
    """A scripted bot that reports its moves as coming from a given model."""

    def __init__(self, inner, model: str) -> None:
        self.inner = inner
        self.codename = inner.codename
        self.model = model

    async def act(self, view):
        action, meta = await self.inner.act(view)
        return action, meta.model_copy(update={"model": self.model})


def _model_game(seed: int):
    """A bot game whose seats are labelled as if played by models (ratings skip bot seats)."""
    seats = [
        SeatInfo(codename=name, model=MODELS[i % len(MODELS)], kind="llm")
        for i, name in enumerate(CODENAMES)
    ]
    players = {
        seat.codename: Labelled(bot, seat.model)
        for seat, bot in zip(seats, bot_players(seed).values(), strict=True)
    }
    state = asyncio.run(play_match(seats, players, seed=seed, game_id=f"r{seed}"))
    return to_log(state)


def test_leaderboard_accounts_for_every_seat() -> None:
    logs = [_model_game(seed) for seed in range(8)]
    board = build_leaderboard(logs)
    assert board.games == 8
    assert board.operative_wins + board.double_agent_wins == 8
    assert sum(m.seats for m in board.models) == 8 * 6
    assert sum(m.operative.seats for m in board.models) == 8 * 4
    assert sum(m.double_agent.seats for m in board.models) == 8 * 2
    assert sum(m.operative.wins for m in board.models) == 4 * board.operative_wins
    assert [m.score for m in board.models] == sorted((m.score for m in board.models), reverse=True)
    # Scripted Double Agents lie, and the fact-checker counts every lie.
    assert sum(m.lies for m in board.models) > 0


def test_games_where_a_seat_switched_models_are_not_rated() -> None:
    log = _model_game(5)
    first_move = next(i for i, e in enumerate(log.events) if e["type"] == "spoke")
    swapped = log.model_copy(deep=True)
    swapped.events[first_move]["meta"]["model"] = "some-other-model"
    assert build_leaderboard([log]).games == 1
    assert build_leaderboard([swapped]).games == 0


def test_games_with_bot_seats_are_not_rated() -> None:
    seats = [SeatInfo(codename=name, model="scripted", kind="bot") for name in CODENAMES]
    state = asyncio.run(play_match(seats, bot_players(3), seed=3, game_id="bots"))
    assert build_leaderboard([to_log(state)]).games == 0

"""Crash-safety: an interrupted game can be resumed from its event log and ends identically."""

from __future__ import annotations

import asyncio

import pytest

from double_agent.engine import Action, ActionMeta, GameState, Phase, PlayerView, dump_event
from double_agent.match import play_match
from double_agent.players import ScriptedPlayer

from .conftest import CODENAMES, bot_players, bot_seats, run_game


class QuotaGone(RuntimeError):
    pass


class DiesAtRaid(ScriptedPlayer):
    async def act(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        if view.phase is Phase.RAID:
            raise QuotaGone("daily token cap reached")
        return await super().act(view)


@pytest.mark.parametrize("seed", [4, 21, 77])
def test_resumed_game_matches_an_uninterrupted_one(seed: int) -> None:
    uninterrupted = [dump_event(e) for e in run_game(seed).events]

    crashed: list[GameState] = []
    players = {name: DiesAtRaid(name, seed=seed) for name in CODENAMES}
    with pytest.raises(QuotaGone):
        asyncio.run(
            play_match(
                bot_seats(), players, seed=seed, game_id=f"test{seed}", on_crash=crashed.append
            )
        )
    (partial,) = crashed
    assert not partial.finished and partial.phase is Phase.RAID

    saved = [dump_event(e) for e in partial.events]
    resumed = asyncio.run(play_match(bot_seats(), bot_players(seed), events=saved))
    assert resumed.finished
    assert [dump_event(e) for e in resumed.events] == uninterrupted

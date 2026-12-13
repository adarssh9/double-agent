from __future__ import annotations

import asyncio
from collections.abc import Mapping

from double_agent.engine import GameState, SeatInfo
from double_agent.match import play_match
from double_agent.players import Player, ScriptedPlayer

CODENAMES = ["Viper", "Raven", "Ghost", "Onyx", "Nova", "Echo"]


def bot_seats() -> list[SeatInfo]:
    return [SeatInfo(codename=name, model="scripted", kind="bot") for name in CODENAMES]


def bot_players(seed: int, *, sentinels: bool = False) -> dict[str, Player]:
    return {name: ScriptedPlayer(name, seed=seed, sentinels=sentinels) for name in CODENAMES}


def run_game(seed: int, players: Mapping[str, Player] | None = None) -> GameState:
    return asyncio.run(
        play_match(bot_seats(), players or bot_players(seed), seed=seed, game_id=f"test{seed}")
    )

"""Run a full match and save it as a replayable game log."""

from __future__ import annotations

import random
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from ..analysis import SeatSummary, summarize
from ..engine import (
    Event,
    GameCreated,
    GameState,
    Role,
    SeatInfo,
    dump_event,
    new_game,
    parse_event,
    replay,
)
from ..players.base import Player
from .graph import build_match_graph

EventSink = Callable[[Event], None]


class GameLog(BaseModel):
    """Everything needed to replay and analyse a game. This is what the frontend loads."""

    version: int = 1
    game_id: str
    created_at: datetime
    seed: int
    seats: list[SeatInfo]
    winner: Role | None
    summary: list[SeatSummary]
    events: list[dict[str, object]]


CrashSink = Callable[[GameState], None]


async def play_match(
    seats: Sequence[SeatInfo],
    players: Mapping[str, Player],
    *,
    seed: int | None = None,
    game_id: str | None = None,
    on_event: EventSink | None = None,
    on_crash: CrashSink | None = None,
    max_attempts: int = 3,
    events: Sequence[dict[str, Any]] | None = None,
) -> GameState:
    """Play a game to the end, streaming events to ``on_event``.

    Pass ``events`` (a saved, unfinished event log) to resume a game exactly where it stopped:
    the engine rebuilds the state from the log and the graph carries on from there. If the
    game crashes or is interrupted, ``on_crash`` receives the state so far so it can be saved.
    """
    if events is None:
        seed = random.SystemRandom().randrange(2**31) if seed is None else seed
        created = new_game(seed, seats, game_id or uuid.uuid4().hex[:8])
        log = [dump_event(created)]
    else:
        log = list(events)
        created = parse_event(log[0])  # type: ignore[assignment]
        if not isinstance(created, GameCreated):
            raise ValueError("an event log must start with game_created")
    if on_event:
        for data in log:
            on_event(parse_event(data))

    graph = build_match_graph(players, max_attempts=max_attempts)
    config = {
        "recursion_limit": 500,
        "run_name": f"Double Agent match {created.game_id}",
        "tags": ["double-agent", *sorted({seat.model for seat in created.seats})],
        "metadata": {
            "game_id": created.game_id,
            "seed": created.seed,
            "resumed_from": len(log) if events is not None else None,
            "seats": {seat.codename: seat.model for seat in created.seats},
        },
    }
    try:
        async for update in graph.astream(
            {"events": list(log)},
            config=config,  # type: ignore[arg-type]
            stream_mode="updates",
        ):
            for node_update in update.values():
                for data in (node_update or {}).get("events", []):
                    log.append(data)
                    if on_event:
                        on_event(parse_event(data))
    except BaseException:
        if on_crash:
            on_crash(replay(parse_event(data) for data in log))
        raise
    return replay(parse_event(data) for data in log)


def to_log(state: GameState) -> GameLog:
    return GameLog(
        game_id=state.game_id,
        created_at=datetime.now(UTC),
        seed=state.seed,
        seats=state.seats,
        winner=state.result.winner if state.result else None,
        summary=summarize(state),
        events=[dump_event(event) for event in state.events],
    )


def save_log(log: GameLog, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{log.created_at:%Y%m%d-%H%M%S}-{log.game_id}.json"
    path.write_text(log.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_log(path: Path) -> GameLog:
    return GameLog.model_validate_json(path.read_text(encoding="utf-8"))

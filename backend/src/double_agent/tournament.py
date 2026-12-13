"""Run a batch of games with balanced lineups, then refresh the leaderboard.

Lineups rotate through the model pool so every model holds about the same number of seats,
and roles are dealt at random per game, so over a tournament each model plays both sides.
All games run in one event loop, sharing provider clients: the Groq key pool remembers which
keys are rate-limited from one game to the next.
"""

from __future__ import annotations

import random
import time
from collections.abc import Sequence
from typing import Any

from rich.console import Console

from .engine import Event, GameState, Role, apply, pending_actors
from .lineup import build_table
from .match import play_match, save_log, to_log
from .players.llm import QuotaExhaustedError
from .settings import Settings

SEATS = 6


def plan_lineup(models: Sequence[str], index: int, rng: random.Random) -> list[str]:
    """Seat assignment for game ``index``: rotate through the pool, then shuffle the seats."""
    if len(models) < 2:
        raise ValueError("a tournament needs at least two models")
    seats = [models[(index * SEATS + i) % len(models)] for i in range(SEATS)]
    rng.shuffle(seats)
    return seats


class _Progress:
    """Keeps a one-line status ('Game 3/10 · R2 whisper · 4 deciding') current."""

    def __init__(self, status: Any, number: int, total: int) -> None:
        self.status = status
        self.prefix = f"Game {number}/{total}"
        self.state: GameState | None = None

    def __call__(self, event: Event) -> None:
        self.state = apply(self.state, event)
        waiting = pending_actors(self.state)
        phase = f"R{self.state.round} {self.state.phase.value}" if self.state.phase else "dealing"
        who = waiting[0] if len(waiting) == 1 else f"{len(waiting)} deciding"
        self.status.update(f"{self.prefix} · {phase} · {who}")


async def run_tournament(
    models: Sequence[str],
    games: int,
    settings: Settings,
    console: Console,
    *,
    seed: int | None = None,
) -> int:
    """Play ``games`` games. Returns how many finished."""
    rng = random.Random(seed)
    clients: dict[str, Any] = {}
    finished = failures = 0
    for index in range(games):
        lineup = plan_lineup(models, index, rng)
        game_seed = rng.randrange(2**31)
        seats, players = build_table(lineup, settings, seed=game_seed, clients=clients)
        partial: list[GameState] = []
        started = time.perf_counter()
        try:
            with console.status(f"Game {index + 1}/{games} · dealing") as status:
                state = await play_match(
                    seats,
                    players,
                    seed=game_seed,
                    on_event=_Progress(status, index + 1, games),
                    on_crash=partial.append,
                )
        except QuotaExhaustedError as exc:
            _save_partial(partial, settings, console)
            console.print(f"[yellow]Stopping the tournament: {exc}[/]")
            break
        except Exception as exc:  # one bad game shouldn't end the tournament
            _save_partial(partial, settings, console)
            failures += 1
            console.print(f"[red]Game {index + 1} failed: {exc!r}[/]")
            if failures >= 2:
                console.print("[red]Two games failed; stopping.[/]")
                break
            continue
        failures = 0
        finished += 1
        path = save_log(to_log(state), settings.games_dir)
        assert state.result is not None
        burn = state.burn
        burned = "nobody burned"
        if burn and burn.burned:
            kind = "traitor" if burn.role is Role.DOUBLE_AGENT else "innocent"
            burned = f"{burn.burned} burned ({kind})"
        winner = "Operatives" if state.result.winner is Role.OPERATIVE else "Double Agents"
        console.print(
            f"[bold]Game {index + 1}/{games}[/] {winner} win · {burned} · raid on "
            f"{state.result.raid} (asset in {state.result.target}) · "
            f"{time.perf_counter() - started:.0f}s · [dim]{path.name}[/]"
        )
    return finished


def _save_partial(partial: list[GameState], settings: Settings, console: Console) -> None:
    if partial and not partial[0].finished:
        path = save_log(to_log(partial[0]), settings.games_dir / "partial")
        console.print(f"[dim]Unfinished game saved for `resume`: {path}[/]")

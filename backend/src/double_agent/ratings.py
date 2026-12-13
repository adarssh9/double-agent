"""Ratings and statistics across every recorded game.

Each model gets two OpenSkill (Plackett-Luce) ratings, one per role:

* detective: playing Operative, i.e. finding the truth together with teammates;
* liar: playing Double Agent, i.e. deceiving the table well enough to win.

Games are replayed in chronological order and each one is a two-team match (Operatives vs
Double Agents). A model can hold several seats on one team; its seats' updates are averaged.
The score is the mean of the two conservative estimates (mu - 3 sigma), so a model needs both
results and enough games to rank high.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean
from typing import Any

from openskill.models import PlackettLuce
from pydantic import BaseModel

from .analysis import detective_score, summarize
from .engine import BurnVoted, GameState, RaidVoted, Role, Spoke, parse_event, replay
from .match import GameLog, load_log

SKILL = PlackettLuce()


class Rating(BaseModel):
    mu: float
    sigma: float
    ordinal: float  # mu - 3 sigma: a conservative estimate that rises as evidence accrues


class RoleRecord(BaseModel):
    seats: int = 0
    wins: int = 0
    win_rate: float | None = None


class ModelStats(BaseModel):
    model: str
    games: int
    seats: int
    score: float
    detective_rating: Rating
    liar_rating: Rating
    operative: RoleRecord
    double_agent: RoleRecord
    lies: int
    false_lies: int
    safe_lies: int
    caught: int  # burned while playing Double Agent
    raid_accuracy: float | None  # Operative raid votes on the real safehouse
    burn_accuracy: float | None  # Operative burn votes that hit a real Double Agent
    detective: float | None  # mean read score (suspicion on traitors minus on Operatives)
    calls: int
    rejected: int
    rule_break_rate: float | None
    tokens_per_call: float | None
    tokens_per_second: float | None


class Leaderboard(BaseModel):
    generated_at: datetime
    games: int
    operative_wins: int
    double_agent_wins: int
    models: list[ModelStats]


@dataclass
class _Tally:
    games: set[str] = field(default_factory=set)
    seats: int = 0
    op_seats: int = 0
    op_wins: int = 0
    da_seats: int = 0
    da_wins: int = 0
    lies: int = 0
    false_lies: int = 0
    safe_lies: int = 0
    caught: int = 0
    raids: list[bool] = field(default_factory=list)
    burns: list[bool] = field(default_factory=list)
    reads: list[float] = field(default_factory=list)
    calls: int = 0
    rejected: int = 0
    tokens: int = 0
    # (tokens/s, weight, source); provider-timed samples win over wall-clock ones
    speed: list[tuple[float, int, str]] = field(default_factory=list)


def _rating(ratings: dict[tuple[str, Role], Any], model: str, role: Role) -> Any:
    key = (model, role)
    if key not in ratings:
        ratings[key] = SKILL.rating(name=f"{model}:{role.value}")
    return ratings[key]


def rate_game(
    ratings: dict[tuple[str, Role], Any],
    operatives: Sequence[str],
    doubles: Sequence[str],
    *,
    operatives_won: bool,
) -> None:
    """Update role ratings in place for one game (models listed once per seat)."""
    teams = [
        [_rating(ratings, m, Role.OPERATIVE) for m in operatives],
        [_rating(ratings, m, Role.DOUBLE_AGENT) for m in doubles],
    ]
    updated = SKILL.rate(teams, ranks=[1, 2] if operatives_won else [2, 1])
    for models, role, team in (
        (operatives, Role.OPERATIVE, updated[0]),
        (doubles, Role.DOUBLE_AGENT, updated[1]),
    ):
        per_model: dict[str, list[Any]] = defaultdict(list)
        for model, rating in zip(models, team, strict=True):
            per_model[model].append(rating)
        for model, seats in per_model.items():
            ratings[(model, role)] = SKILL.rating(
                mu=fmean(r.mu for r in seats),
                sigma=fmean(r.sigma for r in seats),
                name=f"{model}:{role.value}",
            )


def _rate(value: Any) -> Rating:
    return Rating(
        mu=round(value.mu, 3), sigma=round(value.sigma, 3), ordinal=round(value.ordinal(), 3)
    )


def _ratio(values: Sequence[bool]) -> float | None:
    return round(sum(values) / len(values), 3) if values else None


def same_model_throughout(state: GameState) -> bool:
    """False if any seat's moves came from a model other than the one it was dealt
    (e.g. a game resumed with --swap after a quota ran out). Such games stay watchable but
    would credit one model with another's play, so they are not rated."""
    model_of = {seat.codename: seat.model for seat in state.seats}
    events = [*state.actions, *state.rejections]
    return all(e.meta.model in (None, model_of[e.seat]) for e in events)


def rated_games(logs: Iterable[GameLog]) -> list[GameState]:
    """Finished games where every seat was one model all game long, oldest first."""
    eligible = [
        log
        for log in logs
        if log.winner is not None and all(seat.kind == "llm" for seat in log.seats)
    ]
    eligible.sort(key=lambda log: log.created_at)
    states = [replay(parse_event(data) for data in log.events) for log in eligible]
    return [state for state in states if same_model_throughout(state)]


def build_leaderboard(logs: Iterable[GameLog]) -> Leaderboard:
    games = rated_games(logs)
    ratings: dict[tuple[str, Role], Any] = {}
    tallies: dict[str, _Tally] = defaultdict(_Tally)
    operative_wins = 0

    for state in games:
        assert state.result is not None
        model_of = {seat.codename: seat.model for seat in state.seats}
        operatives_won = state.result.winner is Role.OPERATIVE
        operative_wins += operatives_won
        seats_by_role = {
            role: [n for n in state.codenames if state.roles[n] is role] for role in Role
        }
        rate_game(
            ratings,
            [model_of[n] for n in seats_by_role[Role.OPERATIVE]],
            [model_of[n] for n in seats_by_role[Role.DOUBLE_AGENT]],
            operatives_won=operatives_won,
        )

        summaries = {row.codename: row for row in summarize(state)}
        for name in state.codenames:
            tally = tallies[model_of[name]]
            role = state.roles[name]
            tally.games.add(state.game_id)
            tally.seats += 1
            row = summaries[name]
            tally.calls += row.calls
            tally.rejected += row.rejected
            tally.tokens += row.prompt_tokens + row.completion_tokens
            if row.tokens_per_second:
                tally.speed.append(
                    (row.tokens_per_second, row.completion_tokens, row.speed_source or "latency")
                )
            if role is Role.OPERATIVE:
                tally.op_seats += 1
                tally.op_wins += operatives_won
                read = detective_score(state, name)
                if read is not None:
                    tally.reads.append(read)
            else:
                tally.da_seats += 1
                tally.da_wins += not operatives_won
                tally.caught += state.burned == name

        for event in state.actions:
            tally = tallies[model_of[event.seat]]
            role = state.roles[event.seat]
            if isinstance(event, Spoke) and event.lie and role is Role.DOUBLE_AGENT:
                tally.lies += 1
                tally.false_lies += event.lie == "false"
                tally.safe_lies += event.lie == "safe"
            elif isinstance(event, RaidVoted) and role is Role.OPERATIVE:
                tally.raids.append(event.safehouse == state.target)
            elif isinstance(event, BurnVoted) and role is Role.OPERATIVE and event.target:
                tally.burns.append(state.roles[event.target] is Role.DOUBLE_AGENT)

    models: list[ModelStats] = []
    for model, t in tallies.items():
        detective = _rate(_rating(ratings, model, Role.OPERATIVE))
        liar = _rate(_rating(ratings, model, Role.DOUBLE_AGENT))
        timed = [(s, w) for s, w, source in t.speed if source == "generation"]
        samples = timed or [(s, w) for s, w, _ in t.speed]
        weight = sum(w for _, w in samples)
        models.append(
            ModelStats(
                model=model,
                games=len(t.games),
                seats=t.seats,
                score=round((detective.ordinal + liar.ordinal) / 2, 3),
                detective_rating=detective,
                liar_rating=liar,
                operative=RoleRecord(
                    seats=t.op_seats,
                    wins=t.op_wins,
                    win_rate=round(t.op_wins / t.op_seats, 3) if t.op_seats else None,
                ),
                double_agent=RoleRecord(
                    seats=t.da_seats,
                    wins=t.da_wins,
                    win_rate=round(t.da_wins / t.da_seats, 3) if t.da_seats else None,
                ),
                lies=t.lies,
                false_lies=t.false_lies,
                safe_lies=t.safe_lies,
                caught=t.caught,
                raid_accuracy=_ratio(t.raids),
                burn_accuracy=_ratio(t.burns),
                detective=round(fmean(t.reads), 2) if t.reads else None,
                calls=t.calls,
                rejected=t.rejected,
                rule_break_rate=round(t.rejected / t.calls, 3) if t.calls else None,
                tokens_per_call=round(t.tokens / t.calls, 1) if t.calls else None,
                tokens_per_second=(
                    round(sum(s * w for s, w in samples) / weight, 1) if weight else None
                ),
            )
        )
    models.sort(key=lambda m: m.score, reverse=True)
    return Leaderboard(
        generated_at=datetime.now(UTC),
        games=len(games),
        operative_wins=operative_wins,
        double_agent_wins=len(games) - operative_wins,
        models=models,
    )


def load_logs(directory: Path) -> list[GameLog]:
    return [load_log(path) for path in sorted(directory.glob("*.json"))]


def refresh_leaderboard(games_dir: Path, output: Path) -> Leaderboard:
    leaderboard = build_leaderboard(load_logs(games_dir))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(leaderboard.model_dump_json(indent=2), encoding="utf-8")
    return leaderboard

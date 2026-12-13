"""Who sits at the table: codenames, and the model (or bot) behind each one."""

from __future__ import annotations

import asyncio

import groq

from .engine import SeatInfo
from .players import Player, ScriptedPlayer
from .players.groq_player import GroqPlayer
from .settings import Settings

CODENAMES = ("Viper", "Raven", "Ghost", "Onyx", "Nova", "Echo")
BOT = "bot"


class MissingKeyError(RuntimeError):
    pass


def parse_models(spec: str | None, default: str) -> list[str]:
    """'a,b' -> six entries, cycling through the list. 'bot' means a scripted seat.

    ``spec`` (from --models) wins; otherwise ``default`` (also comma-separated) is used.
    """

    def split(text: str) -> list[str]:
        return [part.strip() for part in text.split(",") if part.strip()]

    models = split(spec or "") or split(default)
    if not models:
        raise ValueError("no models given")
    return [models[i % len(models)] for i in range(len(CODENAMES))]


def make_client(settings: Settings) -> groq.AsyncGroq:
    if settings.groq_api_key is None:
        raise MissingKeyError(
            "No Groq API key found. Put GROQ_API_KEY=... in a .env file in the repo root or in "
            "backend/, or set the GROQ_API_KEY environment variable."
        )
    return groq.AsyncGroq(
        api_key=settings.groq_api_key.get_secret_value(), max_retries=1, timeout=90
    )


def build_table(
    models: list[str], settings: Settings, *, seed: int
) -> tuple[list[SeatInfo], dict[str, Player]]:
    seats: list[SeatInfo] = []
    players: dict[str, Player] = {}
    client: groq.AsyncGroq | None = None
    limiters: dict[str, asyncio.Semaphore] = {}
    for codename, model in zip(CODENAMES, models, strict=True):
        if model == BOT:
            seats.append(SeatInfo(codename=codename, model="scripted", kind="bot"))
            players[codename] = ScriptedPlayer(codename, seed=seed)
            continue
        client = client or make_client(settings)
        limiter = limiters.setdefault(model, asyncio.Semaphore(settings.max_concurrency))
        seats.append(SeatInfo(codename=codename, model=model, kind="llm"))
        players[codename] = GroqPlayer(
            codename,
            model,
            client,
            limiter=limiter,
            temperature=settings.temperature,
            reasoning_effort=settings.reasoning_effort,
            max_completion_tokens=settings.max_completion_tokens,
        )
    return seats, players

"""Who sits at the table: codenames, and the model (or bot) behind each one."""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from .engine import SeatInfo
from .players import Player, ScriptedPlayer
from .players.llm import LLMPlayer
from .providers import GeminiBackend, GroqBackend, GroqKeyPool
from .providers.gemini import PREFIX as GEMINI_PREFIX
from .settings import Settings

CODENAMES = ("Viper", "Raven", "Ghost", "Onyx", "Nova", "Echo")
BOT = "bot"

Provider = Literal["bot", "groq", "gemini"]


class MissingKeyError(RuntimeError):
    pass


def provider_of(model: str) -> Provider:
    if model == BOT:
        return "bot"
    return "gemini" if model.startswith(GEMINI_PREFIX) else "groq"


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


def make_groq_pool(settings: Settings) -> GroqKeyPool:
    keys = settings.groq_keys()
    if not keys:
        raise MissingKeyError(
            "No Groq API key found. Put GROQ_API_KEY=... (and optionally GROQ_API_KEY_2, ...) "
            "in a .env file in the repo root or in backend/, or set it in the environment."
        )
    return GroqKeyPool.from_keys(keys)


def make_gemini_client(settings: Settings) -> Any:
    if settings.gemini_api_key is None:
        raise MissingKeyError("No Gemini API key found. Put GEMINI_API_KEY=... in .env.")
    from google import genai

    return genai.Client(api_key=settings.gemini_api_key.get_secret_value())


def build_table(
    models: list[str],
    settings: Settings,
    *,
    seed: int,
    clients: dict[str, Any] | None = None,
) -> tuple[list[SeatInfo], dict[str, Player]]:
    """Seats and players for one game.

    Pass the same ``clients`` dict for several games in one event loop to share provider
    clients (and the Groq pool's rate-limit memory) between them.
    """
    clients = {} if clients is None else clients
    seats: list[SeatInfo] = []
    players: dict[str, Player] = {}
    pool: GroqKeyPool | None = clients.get("groq")
    gemini: Any = clients.get("gemini")
    limiters: dict[str, asyncio.Semaphore] = {}
    for codename, model in zip(CODENAMES, models, strict=True):
        provider = provider_of(model)
        if provider == "bot":
            seats.append(SeatInfo(codename=codename, model="scripted", kind="bot"))
            players[codename] = ScriptedPlayer(codename, seed=seed)
            continue
        limiter = limiters.setdefault(model, asyncio.Semaphore(settings.max_concurrency))
        backend: GroqBackend | GeminiBackend
        if provider == "gemini":
            gemini = clients["gemini"] = gemini or make_gemini_client(settings)
            backend = GeminiBackend(
                model,
                gemini,
                temperature=settings.temperature,
                max_output_tokens=settings.max_completion_tokens,
            )
        else:
            pool = clients["groq"] = pool or make_groq_pool(settings)
            backend = GroqBackend(
                model,
                pool,
                temperature=settings.temperature,
                reasoning_effort=settings.reasoning_effort,
                max_completion_tokens=settings.max_completion_tokens,
            )
        seats.append(SeatInfo(codename=codename, model=backend.model, kind="llm"))
        players[codename] = LLMPlayer(codename, backend, limiter=limiter)
    return seats, players

"""Fake provider clients and helpers shared by the provider tests."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import groq
import httpx

from double_agent.engine import GameState, apply, new_game, next_event

from .conftest import bot_seats


def started_game(seed: int = 2) -> GameState:
    """A dealt game sitting at the first TALK turn."""
    state = apply(None, new_game(seed, bot_seats(), "g"))
    while (event := next_event(state)) is not None:
        apply(state, event)
    return state


def groq_error(cls: type[groq.APIStatusError], status: int, body: dict[str, Any]) -> Exception:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(status, json=body, request=request)
    # Like the SDK, embed the body in the message ("Error code: 429 - {...}").
    return cls(f"Error code: {status} - {body}", response=response, body=body)


def rate_limited(message: str) -> Exception:
    return groq_error(groq.RateLimitError, 429, {"error": {"message": message}})


class FakeGroq:
    """Stands in for groq.AsyncGroq: replies (or raises) from a script, recording requests."""

    def __init__(self, replies: list[Any]) -> None:
        self.replies = replies
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=self)

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=reply), finish_reason="stop")],
            usage=SimpleNamespace(
                prompt_tokens=1000, completion_tokens=200, total_tokens=1200, completion_time=0.4
            ),
        )


class FakeGemini:
    """Stands in for google.genai.Client: client.aio.models.generate_content(...)."""

    def __init__(self, replies: list[Any]) -> None:
        self.replies = replies
        self.calls: list[dict[str, Any]] = []
        self.aio = SimpleNamespace(models=self)

    async def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(
            text=reply,
            usage_metadata=SimpleNamespace(
                prompt_token_count=900, candidates_token_count=60, thoughts_token_count=40
            ),
        )

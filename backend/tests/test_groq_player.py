"""The Groq player against a fake client: parsing, retries on bad JSON, usage accounting."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from double_agent.engine import ActionRejected, Spoke, apply, new_game, next_event
from double_agent.match import take_turn
from double_agent.players import InvalidMove
from double_agent.players.groq_player import GroqPlayer, extract_json

from .conftest import bot_seats


class FakeCompletions:
    def __init__(self, replies: list[str]) -> None:
        self.replies = replies
        self.calls: list[dict] = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.replies.pop(0)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")
            ],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=200),
        )


def fake_player(replies: list[str], codename: str) -> tuple[GroqPlayer, FakeCompletions]:
    completions = FakeCompletions(replies)
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    player = GroqPlayer(
        codename,
        "openai/gpt-oss-120b",
        client,
        limiter=asyncio.Semaphore(1),  # type: ignore[arg-type]
    )
    return player, completions


def started_game():
    state = apply(None, new_game(2, bot_seats(), "g"))
    while (event := next_event(state)) is not None:
        apply(state, event)
    return state


def test_extract_json_tolerates_fences() -> None:
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_bad_json_is_retried_then_accepted() -> None:
    state = started_game()
    speaker = state.actors[0]
    good = (
        '{"private_thought": "Bluff.", "public_message": "I hold floors>3.", '
        '"claimed_clue": "floors > 3", "suspicion": {"Raven": "7"}}'
    )
    player, completions = fake_player(["I refuse to use JSON", good], speaker)
    events = asyncio.run(take_turn(state, speaker, player))
    assert isinstance(events[0], ActionRejected)
    spoke = events[1]
    assert isinstance(spoke, Spoke)
    assert spoke.claimed_clue == "floors>3"
    assert spoke.meta.prompt_tokens == 1000 and spoke.meta.attempts == 2
    # The retry prompt told the model what went wrong.
    assert "rejected" in completions.calls[1]["messages"][-1]["content"]
    schema = completions.calls[0]["response_format"]
    assert schema["type"] == "json_schema" and schema["json_schema"]["strict"] is True
    assert completions.calls[0]["reasoning_effort"] == "medium"


def test_unknown_clue_is_an_invalid_move() -> None:
    state = started_game()
    speaker = state.actors[0]
    from double_agent.engine import observe

    player, _ = fake_player(['{"public_message": "hi", "claimed_clue": "color=red"}'], speaker)
    with pytest.raises(InvalidMove) as info:
        asyncio.run(player.act(observe(state, speaker)))
    assert "claimed_clue" in info.value.errors[0]

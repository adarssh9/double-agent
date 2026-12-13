"""LLMPlayer with both providers, against fake clients: parsing, retries, token accounting."""

from __future__ import annotations

import asyncio

import pytest
from google.genai import errors

from double_agent.engine import ActionRejected, Spoke, observe
from double_agent.match import take_turn
from double_agent.players import InvalidMove
from double_agent.players.llm import LLMPlayer, QuotaExhaustedError, extract_json
from double_agent.providers import GeminiBackend, GroqBackend, GroqKeyPool

from .fakes import FakeGemini, FakeGroq, started_game

GOOD_TALK = (
    '{"private_thought": "Bluff.", "public_message": "I hold floors>3.", '
    '"claimed_clue": "floors > 3", "suspicion": {"Raven": "7"}}'
)


def groq_player(client: FakeGroq, codename: str) -> LLMPlayer:
    backend = GroqBackend("openai/gpt-oss-120b", GroqKeyPool([client]), reasoning_effort="medium")
    return LLMPlayer(codename, backend, limiter=asyncio.Semaphore(1))


def test_extract_json_tolerates_fences_and_thinking() -> None:
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('<think>{maybe}</think>{"a": 2}') == {"a": 2}
    with pytest.raises(ValueError):
        extract_json("no json here")


def test_bad_json_is_retried_then_accepted() -> None:
    state = started_game()
    speaker = state.actors[0]
    client = FakeGroq(["I refuse to use JSON", GOOD_TALK])
    events = asyncio.run(take_turn(state, speaker, groq_player(client, speaker)))
    assert isinstance(events[0], ActionRejected)
    spoke = events[1]
    assert isinstance(spoke, Spoke)
    assert spoke.claimed_clue == "floors>3"
    assert spoke.meta.prompt_tokens == 1000 and spoke.meta.attempts == 2
    assert spoke.meta.generation_ms == 400
    # The retry prompt told the model what went wrong.
    assert "rejected" in client.calls[1]["messages"][-1]["content"]
    response_format = client.calls[0]["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert client.calls[0]["reasoning_effort"] == "medium"


def test_unknown_clue_is_an_invalid_move() -> None:
    state = started_game()
    speaker = state.actors[0]
    client = FakeGroq(['{"public_message": "hi", "claimed_clue": "color=red"}'])
    with pytest.raises(InvalidMove) as info:
        asyncio.run(groq_player(client, speaker).act(observe(state, speaker)))
    assert "claimed_clue" in info.value.errors[0]


def test_gemini_backend_plays_a_move() -> None:
    state = started_game()
    speaker = state.actors[0]
    client = FakeGemini([GOOD_TALK])
    backend = GeminiBackend("gemini-3.5-flash-lite", client)
    player = LLMPlayer(speaker, backend, limiter=asyncio.Semaphore(1))
    action, meta = asyncio.run(player.act(observe(state, speaker)))
    assert action.public_message == "I hold floors>3."  # type: ignore[union-attr]
    assert meta.model == "gemini/gemini-3.5-flash-lite"
    assert meta.prompt_tokens == 900 and meta.completion_tokens == 100  # answer + thinking
    call = client.calls[0]
    assert call["model"] == "gemini-3.5-flash-lite"
    assert call["config"].response_mime_type == "application/json"
    assert call["config"].response_json_schema["required"][0] == "private_thought"
    assert "DOUBLE AGENT" in call["config"].system_instruction


def test_gemini_call_that_hangs_is_abandoned_and_retried() -> None:
    class Hangs(FakeGemini):
        async def generate_content(self, **kwargs):
            if not self.calls:
                self.calls.append(kwargs)
                await asyncio.sleep(10)  # never answers in time
            return await super().generate_content(**kwargs)

    state = started_game()
    speaker = state.actors[0]
    backend = GeminiBackend("gemini-3.8-flash", Hangs([GOOD_TALK]), timeout_s=0.05)
    player = LLMPlayer(speaker, backend, limiter=asyncio.Semaphore(1))
    action, _ = asyncio.run(player.act(observe(state, speaker)))
    assert action.public_message == "I hold floors>3."  # type: ignore[union-attr]


def test_gemini_daily_cap_stops_the_game_for_resume() -> None:
    state = started_game()
    speaker = state.actors[0]
    capped = errors.ClientError(
        429,
        {
            "error": {
                "code": 429,
                "message": "Quota exceeded for metric generate_content_free_tier_requests, "
                "quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                "status": "RESOURCE_EXHAUSTED",
            }
        },
    )
    backend = GeminiBackend("gemini/gemini-3.5-flash-lite", FakeGemini([capped]))
    player = LLMPlayer(speaker, backend, limiter=asyncio.Semaphore(1))
    with pytest.raises(QuotaExhaustedError):
        asyncio.run(player.act(observe(state, speaker)))

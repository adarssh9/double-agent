"""The Groq key pool: fail over between keys on rate limits, stop only when all are spent."""

from __future__ import annotations

import asyncio
import time

import pytest

from double_agent.players.llm import QuotaExhaustedError
from double_agent.providers import GroqBackend, GroqKeyPool
from double_agent.providers.groq import parse_wait
from double_agent.settings import Settings

from .fakes import FakeGroq, rate_limited

SCHEMA = {"name": "m", "strict": True, "schema": {"type": "object"}}
MESSAGES = [{"role": "user", "content": "JSON please"}]


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("Please try again in 23m26.5s. Need more tokens?", 23 * 60 + 26.5),
        ("try again in 1.25s", 1.25),
        ("try again in 2h3m", 2 * 3600 + 3 * 60),
        ("no hint here", None),
    ],
)
def test_parse_wait(text: str, seconds: float | None) -> None:
    assert parse_wait(text) == seconds


def test_rate_limited_key_fails_over_to_the_next_key_immediately() -> None:
    first = FakeGroq([rate_limited("Rate limit reached ... Please try again in 40s.")])
    second = FakeGroq(['{"ok": true}'])
    pool = GroqKeyPool([first, second])
    backend = GroqBackend("openai/gpt-oss-20b", pool)
    started = time.perf_counter()
    completion = asyncio.run(backend.complete(MESSAGES, SCHEMA))
    assert completion.content == '{"ok": true}'
    assert time.perf_counter() - started < 1.0  # no waiting: another key was free
    # The limited key stays benched for that model, but not for other models.
    assert pool.acquire("openai/gpt-oss-20b") == (1, second)
    assert pool.acquire("qwen/qwen3.8-27b") is not None


def test_all_keys_out_for_the_day_raises_quota_exhausted() -> None:
    daily = "Rate limit reached on tokens per day (TPD). Please try again in 23m26.5s."
    pool = GroqKeyPool([FakeGroq([rate_limited(daily)]), FakeGroq([rate_limited(daily)])])
    with pytest.raises(QuotaExhaustedError):
        asyncio.run(GroqBackend("openai/gpt-oss-120b", pool).complete(MESSAGES, SCHEMA))


def test_strict_schemas_only_where_groq_enforces_them() -> None:
    client = FakeGroq(['{"ok": true}', '{"ok": true}'])
    pool = GroqKeyPool([client])
    asyncio.run(GroqBackend("openai/gpt-oss-20b", pool).complete(MESSAGES, SCHEMA))
    asyncio.run(GroqBackend("qwen/qwen3.8-27b", pool).complete(MESSAGES, SCHEMA))
    assert client.calls[0]["response_format"]["type"] == "json_schema"
    assert client.calls[1]["response_format"] == {"type": "json_object"}


def test_requests_rotate_across_keys() -> None:
    pool = GroqKeyPool(["a", "b", "c"])
    picks = [pool.acquire("m")[0] for _ in range(6)]  # type: ignore[index]
    assert sorted(picks) == [0, 0, 1, 1, 2, 2]


def test_settings_collect_numbered_groq_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3", "GROQ_API_KEY_10"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("double_agent.settings.ENV_FILES", ())
    monkeypatch.setenv("GROQ_API_KEY_10", "k10")
    monkeypatch.setenv("GROQ_API_KEY", "k1")
    monkeypatch.setenv("GROQ_API_KEY_2", "k2")
    monkeypatch.setenv("GROQ_API_KEY_3", "k1")  # duplicates are dropped
    assert Settings().groq_keys() == ["k1", "k2", "k10"]

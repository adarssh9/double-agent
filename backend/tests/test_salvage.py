"""Rejected generations that still contain a move are recovered instead of crashing the game."""

from __future__ import annotations

import groq
import httpx

from double_agent.players.groq_player import rejection_reason, salvage_generation


def bad_request(body: dict) -> groq.BadRequestError:
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(400, json=body, request=request)
    return groq.BadRequestError("rejected", response=response, body=body)


def test_tool_call_wrapped_json_is_recovered() -> None:
    exc = bad_request(
        {
            "error": {
                "code": "tool_use_failed",
                "failed_generation": (
                    '{"name": "raid_move", "arguments": {"private_thought": "Lumen fits.", '
                    '"safehouse": "Lumen"}}'
                ),
            }
        }
    )
    assert salvage_generation(exc) == {"private_thought": "Lumen fits.", "safehouse": "Lumen"}


def test_plain_failed_generation_is_recovered() -> None:
    exc = bad_request({"error": {"failed_generation": '{"burn": "Raven"}'}})
    assert salvage_generation(exc) == {"burn": "Raven"}


def test_reasoning_text_with_braces_is_ignored() -> None:
    generation = '<think>Maybe {Lumen}? No: {Juniper}.</think>\n{"safehouse": "Juniper"}'
    exc = bad_request({"error": {"code": "json_validate_failed", "failed_generation": generation}})
    assert salvage_generation(exc) == {"safehouse": "Juniper"}


def test_nothing_to_salvage() -> None:
    exc = bad_request({"error": {"code": "json_validate_failed", "failed_generation": "nope"}})
    assert salvage_generation(exc) is None
    assert rejection_reason(exc) == "Your reply was not valid JSON."

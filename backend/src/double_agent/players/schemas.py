"""Strict JSON schemas for each move, built per turn from the player's view.

With Groq's strict structured outputs the model can only produce replies that match the schema,
so names come from enums: it literally cannot whisper to a burned player, claim a clue that
doesn't exist, or raid a safehouse that isn't on the board. ``private_thought`` comes first so
the model reasons before it commits to a move.
"""

from __future__ import annotations

from typing import Any

from ..engine import ALL_CLUES, Phase, PlayerView

THOUGHT = {
    "type": "string",
    "description": "Your private reasoning. No other player ever sees it.",
}


def nullable_enum(values: list[str]) -> dict[str, Any]:
    return {"type": ["string", "null"], "enum": [*values, None]}


def move_schema(view: PlayerView) -> dict[str, Any]:
    others = view.others
    match view.phase:
        case Phase.TALK:
            claim: dict[str, Any] = (
                nullable_enum([clue.id for clue in ALL_CLUES])
                if view.claims_left
                else {"type": "null"}
            )
            properties: dict[str, Any] = {
                "private_thought": THOUGHT,
                "public_message": {"type": "string"},
                "claimed_clue": claim,
                "suspicion": {
                    "type": "object",
                    "properties": {name: {"type": "integer"} for name in others},
                    "required": others,
                    "additionalProperties": False,
                },
            }
        case Phase.WHISPER:
            properties = {
                "private_thought": THOUGHT,
                "to": nullable_enum(others),
                "message": {"type": "string"},
            }
        case Phase.BURN:
            properties = {"private_thought": THOUGHT, "burn": nullable_enum(others)}
        case _:
            properties = {
                "private_thought": THOUGHT,
                "safehouse": {"type": "string", "enum": [house.name for house in view.board]},
            }
    return {
        "name": f"{view.phase.value}_move",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }

"""Moves a player can propose. Pydantic checks their shape; the rules check legality."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

from .board import Clue
from .types import Phase

_NULL_WORDS = {"", "none", "null", "nobody", "no one", "n/a", "abstain", "skip"}


def nullable_name(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return None if text.lower() in _NULL_WORDS else text


class BaseAction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    private_thought: str = ""

    @field_validator("private_thought", mode="before")
    @classmethod
    def clean_thought(cls, value: Any) -> str:
        return "" if value is None else str(value).strip()[:2000]


class TalkAction(BaseAction):
    kind: Literal["talk"] = "talk"
    public_message: str
    claimed_clue: str | None = None
    suspicion: dict[str, int] = {}

    @field_validator("public_message", mode="before")
    @classmethod
    def clean_message(cls, value: Any) -> str:
        text = "" if value is None else str(value).strip()
        if not text:
            raise ValueError("public_message must not be empty")
        return text[:600]

    @field_validator("claimed_clue", mode="before")
    @classmethod
    def clean_claim(cls, value: Any) -> str | None:
        text = nullable_name(value)
        return None if text is None else Clue.parse(text).id

    @field_validator("suspicion", mode="before")
    @classmethod
    def clean_suspicion(cls, value: Any) -> dict[str, int]:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError('suspicion must be an object like {"Raven": 7}')
        scores: dict[str, int] = {}
        for name, raw in value.items():
            try:
                score = round(float(raw))
            except (TypeError, ValueError):
                raise ValueError(f"suspicion for {name} must be a number from 0 to 10") from None
            scores[str(name).strip()] = max(0, min(10, score))
        return scores


class WhisperAction(BaseAction):
    kind: Literal["whisper"] = "whisper"
    to: str | None = None
    message: str = ""

    @field_validator("to", mode="before")
    @classmethod
    def clean_to(cls, value: Any) -> str | None:
        return nullable_name(value)

    @field_validator("message", mode="before")
    @classmethod
    def clean_message(cls, value: Any) -> str:
        return "" if value is None else str(value).strip()[:600]


class BurnAction(BaseAction):
    kind: Literal["burn"] = "burn"
    burn: str | None = None

    @field_validator("burn", mode="before")
    @classmethod
    def clean_burn(cls, value: Any) -> str | None:
        return nullable_name(value)


class RaidAction(BaseAction):
    kind: Literal["raid"] = "raid"
    safehouse: str

    @field_validator("safehouse", mode="before")
    @classmethod
    def clean_safehouse(cls, value: Any) -> str:
        text = "" if value is None else str(value).strip()
        if text.lower().startswith("safehouse "):
            text = text[len("safehouse ") :].strip()
        if not text:
            raise ValueError("safehouse must name a safehouse on the board")
        return text


Action = TalkAction | WhisperAction | BurnAction | RaidAction

PHASE_ACTION: dict[Phase, type[BaseAction]] = {
    Phase.TALK: TalkAction,
    Phase.WHISPER: WhisperAction,
    Phase.BURN: BurnAction,
    Phase.RAID: RaidAction,
}

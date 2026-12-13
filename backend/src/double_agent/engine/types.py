"""Core enums and constants shared by the whole engine."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class Role(StrEnum):
    OPERATIVE = "operative"
    DOUBLE_AGENT = "double_agent"


class Phase(StrEnum):
    TALK = "talk"
    WHISPER = "whisper"
    BURN = "burn"
    RAID = "raid"


N_PLAYERS = 6
N_DOUBLES = 2
CLUES_PER_OPERATIVE = 2
MAX_CLAIMS = 2
BURN_MIN_VOTES = 2

#: The fixed order of phases. Each entry is (round, phase).
SCHEDULE: tuple[tuple[int, Phase], ...] = (
    (1, Phase.TALK),
    (1, Phase.WHISPER),
    (2, Phase.TALK),
    (2, Phase.WHISPER),
    (2, Phase.BURN),
    (3, Phase.TALK),
    (3, Phase.RAID),
)


class SeatInfo(BaseModel):
    """Who sits in a seat: a codename everyone sees and the model behind it (spectators only)."""

    codename: str
    model: str
    kind: Literal["llm", "bot", "human"] = "llm"

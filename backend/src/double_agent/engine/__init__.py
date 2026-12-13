"""The deterministic game engine. No network calls, no models: pure rules."""

from .actions import PHASE_ACTION, Action, BurnAction, RaidAction, TalkAction, WhisperAction
from .board import ALL_CLUES, CLUE_FORMAT_HELP, Clue, Safehouse, candidates
from .events import (
    ActionMeta,
    ActionRejected,
    BurnResolved,
    BurnVoted,
    Event,
    GameCreated,
    GameOver,
    PhaseStarted,
    RaidVoted,
    Spoke,
    Whispered,
    dump_event,
    parse_event,
)
from .rules import check_action, fallback_action, new_game, next_event, pending_actors, to_event
from .state import GameState, apply, replay
from .types import SCHEDULE, Phase, Role, SeatInfo
from .views import PlayerView, observe

__all__ = [
    "ALL_CLUES",
    "CLUE_FORMAT_HELP",
    "PHASE_ACTION",
    "SCHEDULE",
    "Action",
    "ActionMeta",
    "ActionRejected",
    "BurnAction",
    "BurnResolved",
    "BurnVoted",
    "Clue",
    "Event",
    "GameCreated",
    "GameOver",
    "GameState",
    "Phase",
    "PhaseStarted",
    "PlayerView",
    "RaidAction",
    "RaidVoted",
    "Role",
    "Safehouse",
    "SeatInfo",
    "Spoke",
    "TalkAction",
    "WhisperAction",
    "Whispered",
    "apply",
    "candidates",
    "check_action",
    "dump_event",
    "fallback_action",
    "new_game",
    "next_event",
    "observe",
    "parse_event",
    "pending_actors",
    "replay",
    "to_event",
]

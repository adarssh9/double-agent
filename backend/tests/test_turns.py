"""Illegal moves are rejected with feedback, retried, and finally replaced by a no-op."""

from __future__ import annotations

import asyncio

from double_agent.engine import (
    ActionMeta,
    ActionRejected,
    Phase,
    PlayerView,
    Spoke,
    TalkAction,
    WhisperAction,
    apply,
    new_game,
    next_event,
)
from double_agent.match import take_turn
from double_agent.players import InvalidMove

from .conftest import bot_seats


def started_game():
    state = apply(None, new_game(1, bot_seats(), "t"))
    while (event := next_event(state)) is not None:
        apply(state, event)
    return state


class Scripted:
    def __init__(self, codename: str, replies: list) -> None:
        self.codename = codename
        self.replies = replies
        self.views: list[PlayerView] = []

    async def act(self, view: PlayerView):
        self.views.append(view)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply, ActionMeta(model="fake")


def test_illegal_move_is_retried_with_feedback() -> None:
    state = started_game()
    assert state.phase is Phase.TALK
    speaker = state.actors[0]
    player = Scripted(
        speaker,
        [
            WhisperAction(to="Raven", message="wrong phase"),
            TalkAction(public_message="Hello", claimed_clue="floors>3", suspicion={"raven": 12}),
        ],
    )
    events = asyncio.run(take_turn(state, speaker, player))
    assert isinstance(events[0], ActionRejected)
    assert isinstance(events[1], Spoke)
    assert events[1].meta.attempts == 2
    assert player.views[1].feedback == events[0].errors
    # Names are normalised and scores clamped; missing players default to 5.
    assert events[1].suspicion.get("Raven", 5) <= 10
    assert set(events[1].suspicion) == set(state.living) - {speaker}


def test_unparseable_replies_fall_back_to_silence() -> None:
    state = started_game()
    speaker = state.actors[0]
    player = Scripted(speaker, [InvalidMove(["not JSON"])] * 3)
    events = asyncio.run(take_turn(state, speaker, player, max_attempts=3))
    assert [type(e) for e in events] == [ActionRejected] * 3 + [Spoke]
    assert events[-1].meta.fallback
    assert events[-1].message == "(says nothing)"

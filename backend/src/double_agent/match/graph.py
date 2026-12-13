"""The match loop as a LangGraph graph.

    START -> advance --(talk phase)------> talk ---> advance ...
                     \\-(whisper/vote phase)-> act x N in parallel (Send) ---> advance ...
                     \\-(game over)--------> END

The graph state is just the event log. Every node rebuilds the game by replaying it, asks the
right player(s) for a move, and appends new events. That keeps the engine pure and makes
every checkpoint a complete, replayable game.
"""

from __future__ import annotations

import operator
from collections.abc import Mapping
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from ..engine import (
    ActionRejected,
    Event,
    GameState,
    Phase,
    apply,
    check_action,
    dump_event,
    fallback_action,
    next_event,
    observe,
    parse_event,
    pending_actors,
    replay,
    to_event,
)
from ..players.base import InvalidMove, Player


class MatchState(TypedDict):
    events: Annotated[list[dict[str, Any]], operator.add]


class ActInput(TypedDict):
    seat: str
    events: list[dict[str, Any]]


def rebuild(events: list[dict[str, Any]]) -> GameState:
    return replay(parse_event(data) for data in events)


async def take_turn(
    state: GameState, seat: str, player: Player, *, max_attempts: int = 3
) -> list[Event]:
    """Ask one player for a legal move, retrying with feedback, then fall back to a no-op."""
    produced: list[Event] = []
    feedback: list[str] = []
    for attempt in range(1, max_attempts + 1):
        view = observe(state, seat, feedback)
        try:
            action, meta = await player.act(view)
            action, errors = check_action(state, seat, action)
        except InvalidMove as exc:
            errors, meta = exc.errors, exc.meta
        if not errors:
            meta = meta.model_copy(update={"attempts": attempt})
            produced.append(to_event(state, seat, action, meta))
            return produced
        assert state.phase is not None
        produced.append(
            ActionRejected(
                round=state.round,
                phase=state.phase,
                seat=seat,
                attempt=attempt,
                errors=errors,
                meta=meta,
            )
        )
        feedback = errors
    action = fallback_action(state, seat)
    action, _ = check_action(state, seat, action)
    produced.append(to_event(state, seat, action, meta.model_copy(update={"fallback": True})))
    return produced


def build_match_graph(
    players: Mapping[str, Player], *, max_attempts: int = 3, checkpointer: Any = None
) -> Any:
    async def advance(state: MatchState) -> dict[str, Any]:
        game = rebuild(state["events"])
        new: list[dict[str, Any]] = []
        while (event := next_event(game)) is not None:
            apply(game, event)
            new.append(dump_event(event))
        return {"events": new}

    def route(state: MatchState) -> Any:
        game = rebuild(state["events"])
        if game.finished:
            return END
        if game.phase is Phase.TALK:
            return "talk"
        return [
            Send("act", {"seat": seat, "events": state["events"]}) for seat in pending_actors(game)
        ]

    async def talk(state: MatchState) -> dict[str, Any]:
        game = rebuild(state["events"])
        (seat,) = pending_actors(game)
        events = await take_turn(game, seat, players[seat], max_attempts=max_attempts)
        return {"events": [dump_event(event) for event in events]}

    async def act(payload: ActInput) -> dict[str, Any]:
        game = rebuild(payload["events"])
        seat = payload["seat"]
        events = await take_turn(game, seat, players[seat], max_attempts=max_attempts)
        return {"events": [dump_event(event) for event in events]}

    graph = StateGraph(MatchState)
    graph.add_node("advance", advance)
    graph.add_node("talk", talk)
    graph.add_node("act", act)
    graph.add_edge(START, "advance")
    graph.add_conditional_edges("advance", route, ["talk", "act", END])
    graph.add_edge("talk", "advance")
    graph.add_edge("act", "advance")
    return graph.compile(checkpointer=checkpointer)

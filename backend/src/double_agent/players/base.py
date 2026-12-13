"""The interface every player implements: LLMs, scripted bots and (later) humans."""

from __future__ import annotations

from typing import Protocol

from ..engine import Action, ActionMeta, PlayerView


class InvalidMove(Exception):
    """The player's reply could not be turned into a move. ``errors`` are shown to it on retry."""

    def __init__(self, errors: list[str], meta: ActionMeta | None = None) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors
        self.meta = meta or ActionMeta()


class Player(Protocol):
    codename: str

    async def act(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        """Propose a move for ``view.phase``. May raise InvalidMove."""
        ...

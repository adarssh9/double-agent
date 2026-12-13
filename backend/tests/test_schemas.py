"""Strict move schemas only allow legal names, for every phase of real games."""

from __future__ import annotations

from double_agent.engine import ALL_CLUES, Phase, PlayerView
from double_agent.players import ScriptedPlayer
from double_agent.players.schemas import move_schema

from .conftest import CODENAMES, run_game


class SchemaChecker(ScriptedPlayer):
    def __init__(self, codename: str, seed: int) -> None:
        super().__init__(codename, seed=seed)
        self.checked: set[Phase] = set()

    async def act(self, view: PlayerView):
        schema = move_schema(view)["schema"]
        props = schema["properties"]
        assert schema["required"] == list(props)
        assert next(iter(props)) == "private_thought"
        others = sorted(view.others)
        match view.phase:
            case Phase.TALK:
                assert sorted(props["suspicion"]["required"]) == others
                if view.claims_left:
                    assert set(props["claimed_clue"]["enum"]) == {c.id for c in ALL_CLUES} | {None}
                else:
                    assert props["claimed_clue"] == {"type": "null"}
            case Phase.WHISPER:
                assert sorted(n for n in props["to"]["enum"] if n) == others
            case Phase.BURN:
                assert sorted(n for n in props["burn"]["enum"] if n) == others
            case Phase.RAID:
                assert props["safehouse"]["enum"] == [h.name for h in view.board]
        self.checked.add(view.phase)
        return await super().act(view)


def test_schemas_match_every_view_in_a_game() -> None:
    players = {name: SchemaChecker(name, seed=9) for name in CODENAMES}
    run_game(9, players)
    assert set().union(*(p.checked for p in players.values())) == set(Phase)

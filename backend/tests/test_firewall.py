"""The information firewall: no player ever sees another player's secrets.

Bots stamp unique markers into their private thoughts and whispers. A recording wrapper keeps
every view each player was shown, and we check that no foreign marker or hidden role leaked.
"""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from double_agent.engine import Action, ActionMeta, PlayerView, Role
from double_agent.players import ScriptedPlayer
from double_agent.prompts import build_messages

from .conftest import CODENAMES, run_game


class Recorder:
    def __init__(self, inner: ScriptedPlayer) -> None:
        self.inner = inner
        self.codename = inner.codename
        self.seen: list[tuple[PlayerView, str]] = []

    async def act(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        prompt = "\n".join(m["content"] for m in build_messages(view))
        self.seen.append((view, view.model_dump_json() + prompt))
        return await self.inner.act(view)


@settings(max_examples=15, deadline=None)
@given(st.integers(min_value=0, max_value=2**31))
def test_no_player_sees_anyone_elses_secrets(seed: int) -> None:
    recorders = {
        name: Recorder(ScriptedPlayer(name, seed=seed, sentinels=True)) for name in CODENAMES
    }
    state = run_game(seed, recorders)
    doubles = {name for name, role in state.roles.items() if role is Role.DOUBLE_AGENT}

    for name, recorder in recorders.items():
        assert recorder.seen, f"{name} never acted"
        for view, text in recorder.seen:
            for other in CODENAMES:
                if other != name:
                    assert f"[[thought:{other}:" not in text, f"{name} saw {other}'s thoughts"
            for marker_owner in CODENAMES:
                for marker_target in CODENAMES:
                    marker = f"[[whisper:{marker_owner}->{marker_target}:"
                    if name not in (marker_owner, marker_target):
                        assert marker not in text, f"{name} read a whisper not meant for them"
            if name in doubles:
                assert view.target == state.target
                assert view.partner in doubles - {name}
            else:
                assert view.target is None and view.partner is None
                assert view.decoys == [] and view.framing_clues == []
                burned_double = view.burn is not None and view.burn.role is Role.DOUBLE_AGENT
                if not burned_double:
                    assert "double_agent" not in view.model_dump_json()
                # An Operative is never told which safehouse is real.
                assert "asset is really in" not in text

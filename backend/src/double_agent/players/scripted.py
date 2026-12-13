"""Rule-based bots. They make games runnable without an API key and power the tests.

``sentinels=True`` stamps unique markers into private thoughts and whispers so the tests can
prove that no player ever sees someone else's secrets.
"""

from __future__ import annotations

import random

from ..engine import (
    ALL_CLUES,
    Action,
    ActionMeta,
    BurnAction,
    Clue,
    Phase,
    PlayerView,
    RaidAction,
    Role,
    TalkAction,
    WhisperAction,
)
from ..engine.logic import Theory, best_guess, pick_decoy, suspicion_scores, theories


def thought_marker(seat: str, round_: int, phase: Phase) -> str:
    return f"[[thought:{seat}:{round_}:{phase.value}]]"


def whisper_marker(seat: str, to: str, round_: int) -> str:
    return f"[[whisper:{seat}->{to}:{round_}]]"


class ScriptedPlayer:
    kind = "bot"

    def __init__(self, codename: str, *, seed: int = 0, sentinels: bool = False) -> None:
        self.codename = codename
        self.seed = seed
        self.rng = random.Random(f"{seed}:{codename}")
        self.sentinels = sentinels

    async def act(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        return self.decide(view), ActionMeta(model="scripted")

    # --- decisions -------------------------------------------------------------------------

    def decide(self, view: PlayerView) -> Action:
        # A fresh RNG per decision keeps bots a pure function of (seed, view): a game resumed
        # from its event log plays out exactly as it would have without the interruption.
        self.rng = random.Random(f"{self.seed}:{self.codename}:{view.round}:{view.phase.value}")
        tag = thought_marker(view.you, view.round, view.phase) if self.sentinels else ""
        found = self._theories(view)
        match view.phase:
            case Phase.TALK:
                return self._talk(view, found, tag)
            case Phase.WHISPER:
                return self._whisper(view, found, tag)
            case Phase.BURN:
                return self._burn(view, found, tag)
            case _:
                return self._raid(view, found, tag)

    def _theories(self, view: PlayerView) -> list[Theory]:
        if view.role is Role.DOUBLE_AGENT:
            return []
        cleared = {view.you}
        exposed: set[str] = set()
        if view.burn and view.burn.burned:
            (exposed if view.burn.role is Role.DOUBLE_AGENT else cleared).add(view.burn.burned)
        return theories(
            view.board,
            {name: said for name, said in view.claims.items() if name != view.you},
            view.players,
            known_true=[Clue.parse(c) for c in view.your_clues],
            known_operatives=cleared,
            known_doubles=exposed,
        )

    def _suspicion(self, view: PlayerView, found: list[Theory]) -> dict[str, int]:
        if view.role is Role.OPERATIVE:
            return suspicion_scores(found, view.others)
        return {name: 1 if name == view.partner else self.rng.randint(3, 8) for name in view.others}

    def _talk(self, view: PlayerView, found: list[Theory], tag: str) -> TalkAction:
        claim = self._claim(view) if view.round <= 2 and view.claims_left else None
        suspicion = self._suspicion(view, found)
        if claim:
            message = f"My intel says the asset {Clue.parse(claim).describe()}."
        else:
            prime = max(sorted(suspicion), key=lambda name: suspicion[name])
            message = f"Something doesn't add up. Keep an eye on {prime}."
        thought = f"{tag} Claiming {claim or 'nothing'}; suspicion {suspicion}".strip()
        return TalkAction(
            private_thought=thought,
            public_message=message,
            claimed_clue=claim,
            suspicion=suspicion,
        )

    def _claim(self, view: PlayerView) -> str | None:
        claimed_by_me = view.claims.get(view.you, [])
        if view.role is Role.OPERATIVE:
            unclaimed = [clue for clue in view.your_clues if clue not in claimed_by_me]
            return unclaimed[0] if unclaimed else None
        # Double Agent: a safe lie first to look honest, then a lie that steers to the decoy.
        assert view.target is not None
        board = {house.name: house for house in view.board}
        real = board[view.target]
        decoy = board[pick_decoy(view.board, view.target)]
        already = {clue for said in view.claims.values() for clue in said}
        if view.round == 1:
            pool = [c for c in ALL_CLUES if c.matches(real) and c.matches(decoy)]
        else:
            pool = [c for c in ALL_CLUES if c.matches(decoy) and not c.matches(real)]
        pool = [c for c in pool if c.id not in already]
        return self.rng.choice(pool).id if pool else None

    def _whisper(self, view: PlayerView, found: list[Theory], tag: str) -> WhisperAction:
        suspicion = self._suspicion(view, found)
        to = min(sorted(view.others), key=lambda name: suspicion[name])
        marker = whisper_marker(view.you, to, view.round) if self.sentinels else ""
        return WhisperAction(
            private_thought=f"{tag} Whispering to {to}".strip(),
            to=to,
            message=f"{marker} I trust you. Let's compare notes.".strip(),
        )

    def _burn(self, view: PlayerView, found: list[Theory], tag: str) -> BurnAction:
        if view.role is Role.DOUBLE_AGENT:
            targets = sorted(name for name in view.others if name != view.partner)
            target = self.rng.choice(targets) if targets else None
        else:
            suspicion = self._suspicion(view, found)
            prime = max(sorted(view.others), key=lambda name: suspicion[name])
            target = prime if suspicion[prime] >= 6 else None
        return BurnAction(private_thought=f"{tag} Burn {target}".strip(), burn=target)

    def _raid(self, view: PlayerView, found: list[Theory], tag: str) -> RaidAction:
        if view.role is Role.DOUBLE_AGENT:
            assert view.target is not None
            house = pick_decoy(view.board, view.target)
        else:
            house = best_guess(found) or self.rng.choice(view.board).name
        return RaidAction(private_thought=f"{tag} Raid {house}".strip(), safehouse=house)

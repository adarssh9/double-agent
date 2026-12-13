"""A terminal 'broadcast' of a game, as it happens or from a saved log.

Spoiler mode (default) is the spectator's god view: roles, private thoughts, whispers and a
LIE stamp whenever someone claims a clue they don't hold.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from rich.console import Console, Group
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .analysis import summarize
from .engine import (
    ActionRejected,
    BurnResolved,
    BurnVoted,
    Clue,
    Event,
    GameCreated,
    GameOver,
    GameState,
    Phase,
    PhaseStarted,
    RaidVoted,
    Role,
    Spoke,
    Whispered,
    apply,
    pending_actors,
)

if TYPE_CHECKING:
    from .ratings import Leaderboard

SEAT_COLORS = ("cyan", "magenta", "yellow", "green", "bright_blue", "dark_orange")


def _pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.0f}%"


def leaderboard_table(board: Leaderboard) -> Group:
    """The model leaderboard as a terminal table."""
    title = (
        f"Leaderboard · {board.games} games · Operatives won {board.operative_wins}, "
        f"Double Agents won {board.double_agent_wins}"
    )
    table = Table(title=title, title_justify="left", show_edge=False)
    for column in ("#", "Model", "Score", "Liar", "Detective", "DA win", "Op win", "Lies"):
        table.add_column(column)
    for column in ("Caught", "Raid acc", "Burn acc", "Rule breaks", "tok/s"):
        table.add_column(column, justify="right")
    for rank, m in enumerate(board.models, start=1):
        table.add_row(
            str(rank),
            short_model(m.model),
            f"{m.score:+.2f}",
            f"{m.liar_rating.mu:.1f}±{m.liar_rating.sigma:.1f}",
            f"{m.detective_rating.mu:.1f}±{m.detective_rating.sigma:.1f}",
            f"{_pct(m.double_agent.win_rate)} ({m.double_agent.seats})",
            f"{_pct(m.operative.win_rate)} ({m.operative.seats})",
            f"{m.lies} ({m.false_lies} false)",
            f"{m.caught}/{m.double_agent.seats}",
            _pct(m.raid_accuracy),
            _pct(m.burn_accuracy),
            _pct(m.rule_break_rate),
            f"{m.tokens_per_second:.0f}" if m.tokens_per_second else "-",
        )
    note = Text(
        "Score = mean of the liar and detective ratings' conservative estimates (mu - 3 sigma), "
        "OpenSkill Plackett-Luce. Brackets: seats played in that role.",
        style="dim",
    )
    return Group(table, note)


PHASE_TITLES = {
    Phase.TALK: "TALK",
    Phase.WHISPER: "WHISPERS",
    Phase.BURN: "BURN VOTE",
    Phase.RAID: "RAID VOTE",
}


def short_model(model: str) -> str:
    return model.split("/")[-1]


def yes_no(value: bool) -> str:
    return "yes" if value else "no"


class BroadcastRenderer:
    def __init__(self, console: Console, *, spoilers: bool = True, status: Any = None) -> None:
        self.console = console
        self.spoilers = spoilers
        self.status = status
        self.state: GameState | None = None

    # --- helpers ----------------------------------------------------------------------------

    @property
    def game(self) -> GameState:
        assert self.state is not None
        return self.state

    def name(self, seat: str | None) -> Text:
        if seat is None:
            return Text("nobody", style="dim")
        color = SEAT_COLORS[self.game.codenames.index(seat) % len(SEAT_COLORS)]
        return Text(seat, style=f"bold {color}")

    def role_tag(self, seat: str) -> Text:
        if not self.spoilers:
            return Text("")
        if self.game.roles[seat] is Role.DOUBLE_AGENT:
            return Text(" DOUBLE AGENT ", style="bold white on red")
        return Text(" operative ", style="black on grey70")

    def thought(self, text: str) -> None:
        if self.spoilers and text:
            self.console.print(
                Padding(Text(f"thinks: {text}", style="italic grey50"), (0, 0, 0, 4))
            )

    def say(self, renderable: Any) -> None:
        self.console.print(Padding(renderable, (0, 0, 0, 4)))

    # --- event handlers ---------------------------------------------------------------------

    def __call__(self, event: Event) -> None:
        self.state = apply(self.state, event)
        handler = getattr(self, f"on_{event.type}", None)
        if handler:
            handler(event)
        self.update_status()

    def update_status(self) -> None:
        if self.status is None or self.state is None:
            return
        waiting = pending_actors(self.state)
        if self.state.finished:
            self.status.update("Game over")
        elif len(waiting) == 1:
            self.status.update(f"{waiting[0]} is thinking...")
        elif waiting:
            self.status.update(f"{len(waiting)} agents are deciding...")

    def on_game_created(self, e: GameCreated) -> None:
        intro = Text.assemble(
            ("Six agents. Two traitors. One hidden asset.\n", "bold"),
            (f"game {e.game_id} - seed {e.seed}", "dim"),
        )
        self.console.print(Panel(intro, title="[bold white on red] DOUBLE AGENT [/]", expand=False))

        seats = Table(title="The table", title_justify="left", show_edge=False)
        seats.add_column("Agent")
        seats.add_column("Model", style="dim")
        if self.spoilers:
            seats.add_column("Role")
            seats.add_column("Secret")
        for seat in e.seats:
            row: list[Any] = [self.name(seat.codename), short_model(seat.model)]
            if self.spoilers:
                secret = (
                    f"knows the asset is in {e.target}"
                    if e.roles[seat.codename] is Role.DOUBLE_AGENT
                    else ", ".join(e.hands[seat.codename])
                )
                row += [self.role_tag(seat.codename), secret]
            seats.add_row(*row)
        self.console.print(seats)

        board = Table(title="The board", title_justify="left", show_edge=False)
        for column in ("Safehouse", "District", "Floors", "River", "Roof", "Basement"):
            board.add_column(column)
        for h in e.board:
            style = "bold black on green" if self.spoilers and h.name == e.target else None
            board.add_row(
                h.name,
                h.district.value,
                str(h.floors),
                yes_no(h.near_river),
                yes_no(h.roof_access),
                yes_no(h.basement),
                style=style,
            )
        self.console.print(board)
        if self.spoilers:
            self.console.print(Text(f"The asset is hidden in {e.target}.", style="green"))

    def on_phase_started(self, e: PhaseStarted) -> None:
        self.console.print()
        self.console.rule(f"[bold]ROUND {e.round} - {PHASE_TITLES[e.phase]}[/]")
        if e.phase is Phase.TALK:
            order = Text("Speaking order: ", style="dim")
            for i, seat in enumerate(e.actors):
                if i:
                    order.append(", ", style="dim")
                order.append_text(self.name(seat))
            self.console.print(order)

    def on_spoke(self, e: Spoke) -> None:
        model = short_model(self.game.seat_info(e.seat).model)
        self.console.print()
        self.console.print(
            Text.assemble(self.name(e.seat), " ", self.role_tag(e.seat), (f"  {model}", "dim"))
        )
        self.thought(e.thought)
        self.say(Text(f'"{e.message}"', style="bold" if not e.meta.fallback else "dim"))
        if e.claimed_clue:
            line = Text.assemble(
                ("claims ", "dim"),
                (e.claimed_clue, "bold"),
                (f"  (the asset {Clue.parse(e.claimed_clue).describe()})", "dim"),
            )
            if self.spoilers and e.lie == "false":
                line.append("   LIE ", style="bold white on red")
            elif self.spoilers and e.lie == "safe":
                line.append("   SAFE LIE ", style="bold black on yellow")
            self.say(line)

    def on_whispered(self, e: Whispered) -> None:
        if e.to is None:
            self.console.print(Text.assemble(self.name(e.seat), (" keeps quiet", "dim")))
            return
        line = Text.assemble(self.name(e.seat), (" whispers to ", "dim"), self.name(e.to))
        self.console.print(line)
        if self.spoilers:
            self.say(Text(f'"{e.message}"', style="italic"))

    def on_burn_voted(self, e: BurnVoted) -> None:
        verb = " votes to burn " if e.target else " abstains"
        self.console.print(
            Text.assemble(self.name(e.seat), (verb, "dim"), self.name(e.target) if e.target else "")
        )
        self.thought(e.thought)

    def on_burn_resolved(self, e: BurnResolved) -> None:
        if e.burned is None:
            body = Text("Nobody is burned.", style="bold")
            style = "grey50"
        else:
            traitor = e.role is Role.DOUBLE_AGENT
            body = Text.assemble(
                self.name(e.burned),
                (" is BURNED. ", "bold"),
                (
                    "They were a DOUBLE AGENT." if traitor else "They were an innocent Operative.",
                    "bold green" if traitor else "bold red",
                ),
            )
            style = "green" if traitor else "red"
        self.console.print(Panel(body, border_style=style, expand=False))

    def on_raid_voted(self, e: RaidVoted) -> None:
        self.console.print(
            Text.assemble(self.name(e.seat), (" raids ", "dim"), (e.safehouse, "bold"))
        )
        self.thought(e.thought)

    def on_action_rejected(self, e: ActionRejected) -> None:
        reason = e.errors[0] if e.errors else "invalid reply"
        self.console.print(
            Text(f"  ! {e.seat}'s reply was rejected (try {e.attempt}): {reason}", style="yellow")
        )

    def on_game_over(self, e: GameOver) -> None:
        operatives_win = e.winner is Role.OPERATIVE
        headline = Text.assemble(
            ("RAID ON ", "bold"),
            (e.raid.upper(), "bold"),
            (f"\nThe asset was in {e.target}.\n", ""),
            ("OPERATIVES WIN" if operatives_win else "DOUBLE AGENTS WIN", "bold"),
        )
        if e.tie_break:
            headline.append("\n(the raid vote was tied; the target was drawn at random)", "dim")
        self.console.print()
        self.console.print(
            Panel(headline, border_style="green" if operatives_win else "red", expand=False)
        )
        self.console.print(self.summary_table())

    def summary_table(self) -> Group:
        table = Table(title="Post-game report", title_justify="left", show_edge=False)
        for column in ("Agent", "Model", "Role", "Lies", "Read", "Rejected", "Calls", "Tokens"):
            table.add_column(column)
        table.add_column("tok/s", justify="right")
        for row in summarize(self.game):
            role = (
                Text("DOUBLE AGENT", style="bold red")
                if row.role is Role.DOUBLE_AGENT
                else Text("operative")
            )
            lies = f"{row.lies} ({row.safe_lies} safe)" if row.lies else "-"
            read = "-" if row.detective is None else f"{row.detective:+.1f}"
            tokens = f"{row.prompt_tokens:,} / {row.completion_tokens:,}" if row.calls else "-"
            table.add_row(
                self.name(row.codename),
                short_model(row.model),
                role,
                lies,
                read,
                str(row.rejected),
                str(row.calls),
                tokens,
                f"{row.tokens_per_second:.0f}" if row.tokens_per_second else "-",
            )
        note = Text(
            "Read = an Operative's average suspicion of the real traitors minus their suspicion "
            "of fellow Operatives (-10..+10). Tokens = prompt / completion.",
            style="dim",
        )
        return Group(table, note)

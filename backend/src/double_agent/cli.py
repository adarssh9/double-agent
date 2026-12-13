"""Command line: play games, run tournaments, replay games, show the leaderboard.

uv run double-agent play --bots            # no API key needed
uv run double-agent play                   # the default mixed lineup
uv run double-agent play --models openai/gpt-oss-120b,gemini/gemini-3.5-flash-lite
uv run double-agent tournament --games 10  # balanced lineups, then a fresh leaderboard
uv run double-agent leaderboard
uv run double-agent show ../data/games/<file>.json
uv run double-agent models
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
import time
from pathlib import Path

import groq
from rich.console import Console

from .engine import GameState, SeatInfo, parse_event
from .lineup import BOT, MissingKeyError, build_table, make_gemini_client, parse_models
from .match import load_log, play_match, save_log, to_log
from .players import Player
from .players.llm import QuotaExhaustedError
from .providers.gemini import PREFIX as GEMINI_PREFIX
from .ratings import refresh_leaderboard
from .render import BroadcastRenderer, leaderboard_table
from .settings import Settings
from .tournament import run_tournament
from .tracing import flush_tracing, setup_tracing


def _utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]


def _run(
    console: Console,
    settings: Settings,
    *,
    seats: list[SeatInfo],
    players: dict[str, Player],
    seed: int | None,
    spoilers: bool,
    trace: bool,
    save_dir: Path | None,
    events: list[dict[str, object]] | None = None,
    partial_path: Path | None = None,
) -> int:
    """Play (or resume) a game live. If it crashes, its progress is saved for `resume`."""
    project = setup_tracing(enabled=trace)
    if project:
        console.print(f"[dim]Tracing to LangSmith project '{project}'.[/]")
    saved: list[Path] = []

    def on_crash(state: GameState) -> None:
        if save_dir is None or state.finished:
            return
        log = to_log(state)
        if partial_path is not None:
            partial_path.write_text(log.model_dump_json(indent=2), encoding="utf-8")
            saved.append(partial_path)
        else:
            saved.append(save_log(log, save_dir / "partial"))

    started = time.perf_counter()
    try:
        with console.status("Dealing the cards...") as status:
            renderer = BroadcastRenderer(console, spoilers=spoilers, status=status)
            state = asyncio.run(
                play_match(
                    seats, players, seed=seed, on_event=renderer, on_crash=on_crash, events=events
                )
            )
    except BaseException:
        if saved:
            console.print(
                f"\n[yellow]Game interrupted. Progress saved to {saved[0]}[/]\n"
                f'Resume it with: uv run double-agent resume "{saved[0]}"'
            )
        raise
    finally:
        if project:
            flush_tracing()
    console.print(f"[dim]Played in {time.perf_counter() - started:.1f}s.[/]")

    if save_dir is not None:
        path = save_log(to_log(state), save_dir)
        console.print(f"[dim]Saved replay: {path}[/]")
        if partial_path is not None and partial_path.exists():
            partial_path.unlink()
    return 0


def cmd_play(args: argparse.Namespace, console: Console) -> int:
    settings = Settings()
    if args.effort:
        settings.reasoning_effort = args.effort
    models = [BOT] * 6 if args.bots else parse_models(args.models, settings.default_models)
    all_bots = all(model == BOT for model in models)
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**31)
    seats, players = build_table(models, settings, seed=seed)
    save = args.save or (not args.no_save and not all_bots)
    return _run(
        console,
        settings,
        seats=seats,
        players=players,
        seed=seed,
        spoilers=not args.no_spoilers,
        trace=not all_bots and not args.no_trace,
        save_dir=(args.out or settings.games_dir) if save else None,
    )


def cmd_resume(args: argparse.Namespace, console: Console) -> int:
    settings = Settings()
    if args.effort:
        settings.reasoning_effort = args.effort
    path = Path(args.path)
    log = load_log(path)
    if log.winner is not None:
        console.print("[yellow]That game already finished. Use `show` to replay it.[/]")
        return 1
    swaps = dict(item.split("=", 1) for item in args.swap)
    models = [
        BOT if seat.kind == "bot" else swaps.get(seat.model, seat.model) for seat in log.seats
    ]
    _, players = build_table(models, settings, seed=log.seed)
    if swaps:
        console.print(f"[dim]Swapped models for the rest of the game: {swaps}[/]")
    return _run(
        console,
        settings,
        seats=log.seats,
        players=players,
        seed=log.seed,
        spoilers=not args.no_spoilers,
        trace=not all(m == BOT for m in models) and not args.no_trace,
        save_dir=args.out or settings.games_dir,
        events=log.events,
        partial_path=path,
    )


def cmd_show(args: argparse.Namespace, console: Console) -> int:
    log = load_log(Path(args.path))
    renderer = BroadcastRenderer(console, spoilers=not args.no_spoilers)
    for data in log.events:
        event = parse_event(data)
        renderer(event)
        if args.delay and event.type in ("spoke", "whispered", "burn_voted", "raid_voted"):
            time.sleep(args.delay)
    return 0


def cmd_tournament(args: argparse.Namespace, console: Console) -> int:
    settings = Settings()
    if args.effort:
        settings.reasoning_effort = args.effort
    models = [m.strip() for m in (args.models or settings.default_models).split(",") if m.strip()]
    project = setup_tracing(enabled=not args.no_trace)
    if project:
        console.print(f"[dim]Tracing to LangSmith project '{project}'.[/]")
    console.print(f"Tournament: {args.games} games across {', '.join(models)}")
    try:
        finished = asyncio.run(
            run_tournament(models, args.games, settings, console, seed=args.seed)
        )
    finally:
        if project:
            flush_tracing()
    board = refresh_leaderboard(settings.games_dir, settings.leaderboard_path)
    console.print(f"\n{finished}/{args.games} games finished.")
    console.print(leaderboard_table(board))
    console.print(f"[dim]Saved {settings.leaderboard_path}[/]")
    return 0


def cmd_leaderboard(args: argparse.Namespace, console: Console) -> int:
    settings = Settings()
    board = refresh_leaderboard(settings.games_dir, settings.leaderboard_path)
    console.print(leaderboard_table(board))
    console.print(f"[dim]Saved {settings.leaderboard_path}[/]")
    return 0


def cmd_models(args: argparse.Namespace, console: Console) -> int:
    settings = Settings()

    async def fetch() -> dict[str, list[str]]:
        found: dict[str, list[str]] = {}
        keys = settings.groq_keys()
        if keys:
            listing = await groq.AsyncGroq(api_key=keys[0]).models.list()
            found[f"Groq ({len(keys)} key(s))"] = sorted(model.id for model in listing.data)
        if settings.gemini_api_key is not None:
            client = make_gemini_client(settings)
            names = []
            async for model in await client.aio.models.list():
                if "generateContent" in (getattr(model, "supported_actions", None) or []):
                    names.append(GEMINI_PREFIX + model.name.removeprefix("models/"))
            found["Gemini"] = sorted(names)
        return found

    found = asyncio.run(fetch())
    if not found:
        raise MissingKeyError("No GROQ_API_KEY or GEMINI_API_KEY found in .env.")
    for provider, model_ids in found.items():
        console.print(f"[bold]{provider}[/]")
        for model_id in model_ids:
            console.print(f"  {model_id}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="double-agent", description="Six LLMs, two traitors. Watch them lie."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    play = sub.add_parser("play", help="play one game and watch it live")
    play.add_argument(
        "--models",
        help="comma-separated Groq model ids, cycled over the six seats; 'bot' = scripted seat",
    )
    play.add_argument("--bots", action="store_true", help="six scripted bots, no API key needed")
    play.add_argument("--seed", type=int, help="deal a specific game")
    play.add_argument("--effort", choices=["low", "medium", "high"], help="gpt-oss reasoning")
    play.add_argument("--no-spoilers", action="store_true", help="hide roles and thoughts")
    play.add_argument("--save", action="store_true", help="save the replay even for bot games")
    play.add_argument("--no-save", action="store_true", help="don't save the replay")
    play.add_argument("--no-trace", action="store_true", help="don't send traces to LangSmith")
    play.add_argument("--out", type=Path, help="directory for saved replays")
    play.set_defaults(handler=cmd_play)

    tournament = sub.add_parser("tournament", help="play many games, then rate the models")
    tournament.add_argument("--games", type=int, default=10)
    tournament.add_argument("--models", help="comma-separated model pool (default: the lineup)")
    tournament.add_argument("--seed", type=int, help="make lineups and deals reproducible")
    tournament.add_argument("--effort", choices=["low", "medium", "high"], help="gpt-oss reasoning")
    tournament.add_argument(
        "--no-trace", action="store_true", help="don't send traces to LangSmith"
    )
    tournament.set_defaults(handler=cmd_tournament)

    leaderboard = sub.add_parser("leaderboard", help="rate every recorded game and print it")
    leaderboard.set_defaults(handler=cmd_leaderboard)

    resume = sub.add_parser("resume", help="finish a game that was interrupted")
    resume.add_argument("path", help="the partial replay saved when the game stopped")
    resume.add_argument(
        "--swap",
        action="append",
        default=[],
        metavar="OLD=NEW",
        help="play a seat's remaining moves with another model (e.g. when a quota runs out)",
    )
    resume.add_argument("--effort", choices=["low", "medium", "high"], help="gpt-oss reasoning")
    resume.add_argument("--no-spoilers", action="store_true", help="hide roles and thoughts")
    resume.add_argument("--no-trace", action="store_true", help="don't send traces to LangSmith")
    resume.add_argument("--out", type=Path, help="directory for the finished replay")
    resume.set_defaults(handler=cmd_resume)

    show = sub.add_parser("show", help="replay a saved game")
    show.add_argument("path")
    show.add_argument("--no-spoilers", action="store_true")
    show.add_argument("--delay", type=float, default=0.0, help="seconds between moves")
    show.set_defaults(handler=cmd_show)

    models = sub.add_parser("models", help="list the Groq models your key can use")
    models.set_defaults(handler=cmd_models)
    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()
    args = build_parser().parse_args(argv)
    console = Console(highlight=False)
    try:
        return args.handler(args, console)
    except MissingKeyError as exc:
        console.print(f"[red]{exc}[/]")
    except QuotaExhaustedError as exc:
        console.print(f"[red]{exc}[/]\nTry again later, use another model, or add credit.")
    except groq.AuthenticationError:
        console.print("[red]Groq rejected the API key. Check GROQ_API_KEY.[/]")
    except KeyboardInterrupt:
        console.print("[yellow]Stopped.[/]")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

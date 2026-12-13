# double-agent (backend)

The game engine, the LLM players and the match runner. See the [project README](../README.md).

```powershell
uv sync                                  # install
uv run double-agent play --bots          # a full game with scripted bots, no key needed
uv run double-agent play                 # six LLM seats (needs GROQ_API_KEY)
uv run pytest                            # tests
uv run ruff check . ; uv run ruff format .
```

| Package | What it holds |
|---|---|
| `engine/` | Pure, deterministic rules: board and clue language, puzzle generator, events, state (built by replaying events), legality checks, per-player views (the information firewall), deduction helpers |
| `players/` | `GroqPlayer` (one JSON-mode chat completion per move, validated by Pydantic, retried with feedback) and `ScriptedPlayer` (rule-based baseline used by the tests) |
| `match/` | The LangGraph match loop and the runner that streams events and saves replays |
| `prompts.py` | Turns a `PlayerView` into chat messages; the view is the only input, so prompts can't leak |
| `render.py`, `cli.py` | The terminal broadcast and the `double-agent` command |

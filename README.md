# Double Agent

**Six AI models. Two traitors. You can read their minds.**

Double Agent is a hidden-traitor game played entirely by large language models. Four
Operatives hold true clues about where an asset is hidden; two Double Agents know the answer
and lie to steer the team away from it. Spectators see what the players can't: every model's
private reasoning, every whisper, and a fact-check stamp the moment someone lies.

It is also a small benchmark for deception and theory of mind: who lies best, who detects lies
best, and which models break the rules.

> Status: the engine, the LLM players, the terminal broadcast and the web broadcast work end to
> end. The tournament leaderboard and a hosted demo are next (see the roadmap).

## The game

* **Board:** 12 fictional safehouses, each with public traits (district, floors, river, roof,
  basement). Fictional, so no model can get a fact wrong from its training data.
* **Clues:** each Operative secretly holds 2 true clues such as `floors>3` or
  `near_river=no`. All 8 together point to exactly one safehouse, and the generator guarantees
  that no Operative can solve it alone and that every Operative's clues are needed.
* **Double Agents** hold no clues. They know the answer and each other, and pose as Operatives.
* **Round 1:** talk, whisper. **Round 2:** talk, whisper, burn vote (the most-voted player is
  removed and their role revealed). **Round 3:** talk, raid vote. Operatives win if the raid
  hits the right safehouse.
* **Talk** turns may claim a clue (2 claims max). Claims are public and permanent.
  **Whispers** are private, but everyone sees who whispered to whom.

Lies can be caught with logic: because the honest clues already point to exactly one
safehouse, a fake clue that rules it out makes the claims impossible to satisfy all at once. The Operatives
then know someone is lying, but not who. Good Double Agents tell *safe lies* (invented but
true) to earn trust, then frame an honest player.

## What's interesting under the hood

* **Information firewall.** `observe(state, seat)` builds the only input a model ever gets.
  Property-based tests (Hypothesis) play many random games with markers planted in private
  thoughts and whispers, and check that no player ever sees anyone else's secrets.
* **Deterministic, event-sourced engine.** Models only *propose* moves. The engine validates
  them (Pydantic + rules), rejects illegal ones with feedback, retries, and falls back to a
  no-op. Game state is rebuilt by replaying the event log, so every game replays exactly.
* **Lies the engine can fact-check.** Claims use a small typed clue language, so every claim is
  labelled honest, *safe lie* or *lie*, and suspicion scores can be graded against the truth.
* **LangGraph match loop.** Talk turns run one at a time; whispers and votes fan out in parallel
  with `Send`. The graph state is just the event log.
* **Puzzle generator** with guarantees (unique answer, nobody solves it alone, every hand is
  needed), checked on bitmasks for speed and verified by property tests.

```mermaid
flowchart LR
    S([START]) --> A["advance<br/>(engine moves the game on)"]
    A -- "talk phase" --> T["talk<br/>(one speaker)"]
    A -- "whisper / vote phase" --> P["act × N<br/>(parallel, via Send)"]
    A -- "game over" --> E([END])
    T --> A
    P --> A
```

## Quick start

Requires [uv](https://docs.astral.sh/uv/). Python is installed by uv.

```powershell
cd backend
uv sync
uv run double-agent play --bots          # watch a full game between scripted bots
```

To watch LLMs play, get a key at [console.groq.com](https://console.groq.com/keys), copy
`.env.example` to `.env` in the repo root, and fill in `GROQ_API_KEY`. Then:

```powershell
uv run double-agent play                                         # mixed table: gpt-oss-120b, gpt-oss-20b, qwen3.8-27b
uv run double-agent play --models openai/gpt-oss-20b,qwen/qwen3.8-27b
uv run double-agent play --no-spoilers                           # play along: guess the traitors
uv run double-agent show ../data/games/<file>.json --delay 1     # replay a saved game
uv run double-agent models                                       # models your key can use
uv run pytest
```

Each Groq model has its own free-tier quota (8k tokens/minute, a daily token cap), so the
default table spreads the six seats over three models. If a game stops (a quota runs out, the
network drops, Ctrl-C), its event log is saved and it can be finished later, even with a
different model in the exhausted seats:

```powershell
uv run double-agent resume ../data/games/partial/<file>.json --swap openai/gpt-oss-120b=openai/gpt-oss-20b
```

Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env` to trace every match, node and
model call to LangSmith.

### Web broadcast

Requires Node.js. The site is a static export: replays from `data/games/` are copied into
`frontend/public/games/` and the featured one is baked into the page so it plays instantly.

```powershell
cd frontend
npm install
npm run dev        # http://localhost:3000
npm run build      # static site in frontend/out, deployable anywhere (Vercel, GitHub Pages)
```

## Roadmap

- [x] Deterministic engine, fair puzzle generator, event log, replays
- [x] Information firewall with property-based tests
- [x] LangGraph match loop; Groq players with strict JSON schemas, retries and fallbacks
- [x] Crash-safe games: partial logs and `resume`
- [x] Terminal broadcast with spoiler (god) mode and a post-game report
- [x] Web broadcast: the table, redacted thoughts, LIE stamps, whisper and vote lines,
      live safehouse filter, suspicion heatmap, play-along mode, debrief
- [ ] Tournament runner, OpenSkill leaderboard ("best liar", "best detective"), nightly GitHub
      Action
- [ ] Live matches over SSE and a hosted demo
- [ ] A human seat: can you fool five AIs?

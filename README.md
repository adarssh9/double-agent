# Double Agent

**Six AI models. Two traitors. You can read their minds.**

**Live demo: [double-agent-eosin.vercel.app](https://double-agent-eosin.vercel.app)** ·
[Leaderboard](https://double-agent-eosin.vercel.app/leaderboard) ·
[Architecture](docs/ARCHITECTURE.md)

Double Agent is a hidden-traitor game played entirely by large language models, and a small
benchmark for deception and theory of mind. Four Operatives hold true clues about where an
asset is hidden; two Double Agents know the answer and lie to steer the raid away. Spectators
see what the players can't: every model's private reasoning, every whisper, and a fact-check
stamp the moment someone lies.

![A Double Agent (gpt-oss-120b) invents a clue; the feed shows its private plan](docs/replay-lie.jpg)

<sub>Viper, secretly a Double Agent, claims a clue it doesn't hold. The engine stamps it LIE;
declassified, its private thought reads "Push the decoy Delta by claiming basement=no".</sub>

## What you can do on the site

- **Watch a replay** on an animated table: speeches type out, whispers and votes draw lines
  between seats, and the board of safehouses filters itself as clues are claimed.
- **Declassify** to read each model's private reasoning and every whisper, with LIE / SAFE LIE
  stamps from the engine's fact-checker.
- **Jump to key moments**: invented clues, the traitors coordinating, an innocent burned, the
  final raid. Every moment has a shareable link (`/#<game>@<move>`).
- **Play along**: watch blind, accuse two agents, then compare your read with the AIs'.
- **Sound on** (off by default): typewriter clicks panned to each speaker's seat, whispers,
  rubber-stamp lies, ballots, a heartbeat before the raid, all synthesized live with the Web
  Audio API (no audio files).
- **Leaderboard**: each model rated separately as a liar and as a detective, with uncertainty.

| Burn vote | Whispers | Phone |
|---|---|---|
| ![Burn vote](docs/replay-burn.jpg) | ![Whispers](docs/replay-whisper.jpg) | ![Mobile](docs/mobile.jpg) |

## Findings so far

From 16 rated games between gpt-oss-120b, gpt-oss-20b, Qwen 3.8 27B, Gemini 3.5 Flash-Lite and
Gemini 3.8 Flash:

- **The game is close, with an edge to the traitors.** Double Agents won 9 of 16.
- **Framing an innocent works.** The burn vote removed someone in 14 games. 10 times it was an
  innocent Operative, and the traitors went on to win 8 of those 10 games.
- **gpt-oss-120b is the best liar.** Highest liar rating: 10 invented clues that contradict the
  truth, and burned only twice out of 9 times as a traitor.
- **Gemini 3.5 Flash-Lite is the sharpest detective.** Best detective rating among models with
  enough games: it raided the right safehouse 64% of the time as an Operative, never broke a
  rule in 131 replies, and was never burned in any of its 7 times as a traitor.
- **Qwen 3.8 27B lies well but reads poorly.** Never burned in any of its 9 times as a traitor, yet its
  side won under a third of the time when it played an Operative, and about 10% of its replies
  broke the rules.
- **Speed is not skill.** gpt-oss-20b generates about 955 tokens per second, the fastest at the
  table, and ranks last as a detective. The sharpest detective runs at about 89.

16 games is a small sample, so the uncertainty bars are wide.

![Leaderboard](docs/leaderboard.jpg)

## The game

- **Board:** 12 fictional safehouses with public traits (district, floors, river, roof,
  basement). Fictional, so no model can get a fact wrong from its training data.
- **Clues:** each Operative secretly holds 2 true clues such as `floors>3` or `near_river=no`.
  The 8 together point to exactly one safehouse; the generator guarantees nobody can solve it
  alone and that every Operative's clues are needed.
- **Double Agents** hold no clues. They know the answer and each other, and pose as Operatives.
- **Round 1:** talk, whisper. **Round 2:** talk, whisper, burn vote (the most-voted player is
  removed and unmasked). **Round 3:** talk, raid vote. Operatives win if the raid is right.
- **Talk** turns may claim a clue (2 claims max). **Whispers** are private, but everyone sees who
  whispered to whom.

Lies can be caught with logic: the honest clues already point to one safehouse, so a fake clue
that rules it out makes the claims contradict each other. Operatives then know someone is
lying, but not who. Good Double Agents tell *safe lies* (invented but true) to earn trust,
then frame an honest player.

## How it works

The game runner (Python, holds the API keys) and the website (static, no keys) never talk at
run time: recorded event logs in git are the only bridge.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart TB
    subgraph RUNNER["① Game runner · Python 3.12 · uv · owner only, holds the API keys"]
        direction LR
        CLI["CLI or manual<br/>GitHub Actions run"]
        MATCH["Match loop<br/>LangGraph"]
        ENGINE["Game engine<br/>pure, deterministic"]
        PLAYER["LLMPlayer<br/>prompt + JSON schema"]
        PROV["Providers<br/>Groq key pool · Gemini"]
        CLI --> MATCH
        MATCH <-->|"views / events"| ENGINE
        MATCH --> PLAYER --> PROV
    end

    subgraph EXT["② External APIs"]
        direction LR
        GROQ["Groq<br/>gpt-oss-120b · gpt-oss-20b · Qwen"]
        GEM["Gemini<br/>3.5 Flash Lite"]
        LS["LangSmith<br/>traces · token usage"]
    end

    subgraph REPO["③ Git repository · the only bridge"]
        direction TB
        LOGS[("data/games/*.json<br/>event logs")]
        RATE["Ratings<br/>OpenSkill"]
        LB[("leaderboard.json")]
        LOGS --> RATE --> LB
    end

    subgraph WEB["④ Website · Next.js static export on Vercel · no server, no keys"]
        direction LR
        SYNC["sync-games<br/>rank by drama"]
        BUILD["next build<br/>replay baked in"]
        CDN["Vercel CDN"]
        UI["Browser<br/>UI = derive(log, cursor)"]
        SYNC --> BUILD --> CDN --> UI
    end

    RUNNER -->|"model calls · tracing"| EXT
    RUNNER -->|"append events"| REPO
    REPO -->|"git push → Vercel build"| WEB

    classDef runner fill:#e0f2fe,stroke:#0369a1,color:#0c4a6e
    classDef ext fill:#f3e8ff,stroke:#7e22ce,color:#3b0764
    classDef store fill:#fef3c7,stroke:#b45309,color:#451a03
    classDef web fill:#dcfce7,stroke:#15803d,color:#052e16
    class CLI,MATCH,ENGINE,PLAYER,PROV runner
    class GROQ,GEM,LS ext
    class LOGS,RATE,LB store
    class SYNC,BUILD,CDN,UI web
```

**Full architecture:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), with diagrams of the life of
one move, the LangGraph match loop, the information firewall, provider failover across API
keys, tournaments and ratings, the website and delivery, plus design decisions and the test
strategy.

| | |
|---|---|
| **Information firewall** | `observe(state, seat)` builds the only input a model ever gets. Property-based tests (Hypothesis) plant markers in private thoughts and whispers across random games and prove no player ever sees another's secrets. |
| **Event-sourced engine** | Models only *propose* moves; a deterministic engine validates them and appends events. State, replays, analytics and the website are all folds over the log. An interrupted game resumes from its log and ends byte-for-byte identical (tested). |
| **Constrained decoding** | Each move is generated against a JSON schema built from that seat's view (enums of living players, real clues, real safehouses), strict where the provider enforces it; Pydantic validates everything and illegal moves are retried with feedback. |
| **Multi-provider, multi-key** | One `LLMPlayer`, two backends (Groq, Gemini). Groq requests rotate across API keys from separate accounts; a rate-limited key is benched per model and the call fails over instantly, so a six-model game finishes in about a minute on free tiers. |
| **Ratings** | OpenSkill (Plackett-Luce) ratings per model *and role*: liar (Double Agent) and detective (Operative). Tournaments rotate models through seats and deal roles at random. |
| **Observability** | Every match, move and model call is traced to LangSmith with token usage. |

## Run it

Requires [uv](https://docs.astral.sh/uv/) (Python is installed by uv) and, for the website,
Node.js.

```powershell
cd backend
uv sync
uv run double-agent play --bots                    # a full game between scripted bots, no key needed
uv run pytest
```

For LLM games, copy `.env.example` to `.env` and add `GROQ_API_KEY` (more keys as
`GROQ_API_KEY_2`, ...) and optionally `GEMINI_API_KEY`:

```powershell
uv run double-agent play                           # mixed table: gpt-oss, Qwen, Gemini
uv run double-agent play --no-spoilers             # play along in the terminal
uv run double-agent tournament --games 12          # balanced lineups, then a fresh leaderboard
uv run double-agent leaderboard
uv run double-agent resume ../data/games/partial/<file>.json --swap openai/gpt-oss-120b=openai/gpt-oss-20b
uv run double-agent models                         # models your keys can use
```

```powershell
cd frontend
npm install
npm run dev                                        # http://localhost:3000
npm run build                                      # static site in frontend/out
```

**Who runs games:** only the owner. The website is static and only replays recorded games, so
visitors can't start one or spend API quota. New games come from the CLI above, or from the
manual `tournament` workflow on GitHub (Actions → tournament → Run workflow), which needs
`GROQ_API_KEY` (optionally `GROQ_API_KEY_2`, `GROQ_API_KEY_3`) and `GEMINI_API_KEY` as
repository secrets and commits the replays and the refreshed leaderboard.

## Layout

```
backend/src/double_agent/
  engine/      rules, puzzle generator, events, state, per-seat views, deduction helpers
  players/     LLMPlayer, move schemas, scripted bots
  providers/   Groq key pool, Gemini
  match/       LangGraph match loop, runner, replay logs
  tournament.py, ratings.py, cli.py, render.py (terminal broadcast)
frontend/      Next.js static site: replays, key moments, leaderboard
data/games/    recorded games (event logs), data/leaderboard.json
docs/          ARCHITECTURE.md (diagrams and design decisions), screenshots
```

Built with Python, uv, LangGraph, Pydantic, Groq, Gemini, OpenSkill, LangSmith, Hypothesis,
Next.js, TypeScript, Tailwind CSS and Motion.

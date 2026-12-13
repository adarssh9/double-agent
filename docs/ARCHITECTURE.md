# Architecture

Double Agent has two halves that never talk to each other at run time:

- a **game runner** (Python) that holds the API keys, makes six LLMs play, and writes every
  game as an append-only **event log**;
- a **static website** (Next.js) that replays those logs in the browser.

Git is the only bridge between them. Visitors can't start games or spend API quota, the site
costs nothing to host, and every replay loads instantly.

**Contents:**
[1. System overview](#1-system-overview) ·
[2. Life of one move](#2-life-of-one-move) ·
[3. Match loop](#3-match-loop-langgraph) ·
[4. Information firewall](#4-information-firewall) ·
[5. Event sourcing](#5-event-sourcing-one-log-many-folds) ·
[6. Providers and key pool](#6-providers-one-player-two-backends-many-keys) ·
[7. Tournaments and ratings](#7-tournaments-and-ratings) ·
[8. Website](#8-website) ·
[9. Delivery](#9-delivery) ·
[Design decisions](#design-decisions) ·
[Testing](#testing) ·
[Code map](#code-map)

---

## 1. System overview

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

| Part | Tech | Responsibility |
|---|---|---|
| Game engine | Python, Pydantic | Rules, puzzle generation, legality checks, vote resolution, per-seat views. No network, no models, fully deterministic from a seed. |
| Match loop | LangGraph | Drives turns: one speaker at a time, parallel fan-out for whispers and votes. Graph state is only the event log. |
| Players | Pydantic, LangSmith | `LLMPlayer` turns a view into a prompt and a strict JSON schema, then a validated move. Scripted bots implement the same interface for tests. |
| Providers | groq, google-genai | Transport only: key rotation, rate-limit benching, schema support, recovering rejected generations. |
| Ratings | OpenSkill | Plackett-Luce ratings per model *and* role (liar, detective), plus per-model stats. |
| Website | Next.js 16, React 19, Tailwind 4, Motion, Web Audio | Static replay viewer and leaderboard. Every screen is a pure function of the event log. |

---

## 2. Life of one move

What happens between "it's Raven's turn" and an event landing in the log.

```mermaid
%%{init: {"sequence": {"actorMargin": 24, "width": 120}}}%%
sequenceDiagram
    autonumber
    participant G as Graph node
    participant E as Engine
    participant P as LLMPlayer
    participant K as Key pool
    participant A as Groq / Gemini
    participant L as Event log

    G->>E: replay(events)
    loop up to 3 attempts, then a fallback move
        G->>E: observe(state, seat, feedback)
        E-->>G: PlayerView (this seat only)
        G->>P: act(view)
        P->>P: prompt + schema from view
        P->>K: acquire key
        K-->>P: key k
        P->>A: completion, strict schema
        opt 429 rate limit
            A-->>P: try again in 23m26s
            P->>K: bench k, use next key
        end
        A-->>P: JSON move + usage
        P->>P: parse, validate
        P-->>G: Action + ActionMeta
        G->>E: check_action
        alt illegal
            E-->>G: errors
            G->>L: action_rejected
        else legal
            G->>E: to_event + lie fact-check
            G->>L: spoke · whispered · voted
        end
    end
```

- **Models only propose.** The engine decides legality, so a model can't break a rule, act out
  of turn or vote for a burned player, no matter what it generates.
- **Constrained decoding.** The schema is rebuilt every turn from that seat's view: players,
  clues and safehouses are enums of the *currently* legal values, and `private_thought` comes
  first so the model reasons before it commits.
- **Every move carries metadata:** model, latency, provider generation time, prompt and
  completion tokens, attempts, and whether it was a fallback. The leaderboard's speed figures
  come from provider generation time, not wall-clock latency, so queueing doesn't skew them.

---

## 3. Match loop (LangGraph)

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart LR
    S0(("START")) --> ADV["advance<br/>the engine emits phase_started,<br/>burn_resolved, game_over"]
    ADV -->|"talk phase"| TALK["talk<br/>one speaker at a time"]
    ADV -->|"whisper / burn / raid"| FAN{{"Send: one act per living seat"}}
    FAN --> A1["act · seat 1"]
    FAN --> A2["act · seat 2"]
    FAN --> AN["act · seat N"]
    TALK --> ADV
    A1 --> ADV
    A2 --> ADV
    AN --> ADV
    ADV -->|"game over"| S9(("END"))

    classDef step fill:#e0f2fe,stroke:#0369a1,color:#0c4a6e
    classDef par fill:#fef3c7,stroke:#b45309,color:#451a03
    class ADV,TALK step
    class FAN,A1,A2,AN par
```

The game the loop walks through:

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart TB
    subgraph R1["Round 1"]
        direction LR
        T1["Talk"] --> W1["Whisper"]
    end
    subgraph R2["Round 2"]
        direction LR
        T2["Talk"] --> W2["Whisper"] --> B2["Burn vote<br/>top vote is removed and unmasked"]
    end
    subgraph R3["Round 3"]
        direction LR
        T3["Talk"] --> X3["Raid vote<br/>right safehouse: Operatives win"]
    end
    R1 --> R2 --> R3
```

- The graph state is a single field, `events: Annotated[list, operator.add]`. Parallel `act`
  nodes each return their own events and the reducer merges them.
- Every node rebuilds the game with `replay(events)`, asks the right player(s) and appends
  events. Nodes hold no state of their own, so any checkpoint is a complete, replayable game.
- Talk order rotates every round. Whispers and votes run concurrently, capped by a per-model
  semaphore (3 in-flight requests per model by default).

---

## 4. Information firewall

A hidden-role game is only meaningful if no model can see another's secrets.
`observe(state, seat)` is the only function that builds a model's input, and it is
property-tested.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart TB
    HIDDEN[("Hidden state in the log<br/>roles · real safehouse<br/>clue hands · thoughts<br/>whispers · lie checks")]
    HIDDEN --> OBS{{"observe(state, seat)<br/>the only way in"}}
    HIDDEN -->|"spectators only"| SITE["Replay site<br/>Declassified mode"]
    TEST["Hypothesis property test<br/>bots plant markers in thoughts and whispers;<br/>no view may contain another seat's marker"] -.->|"guards"| OBS
    subgraph VIEW["PlayerView for one seat"]
        direction TB
        PUB["Public<br/>board, speeches, claims,<br/>who whispered to whom,<br/>burn result"]
        OWN["Own<br/>clues if Operative,<br/>last 6 own thoughts,<br/>own whispers, retry feedback"]
        DA["Double Agents only<br/>partner, real safehouse,<br/>best decoys, framing clues"]
    end
    OBS --> VIEW
    VIEW --> LLM["Prompt + JSON schema → model"]

    classDef secret fill:#fee2e2,stroke:#b91c1c,color:#450a0a
    classDef gate fill:#fef3c7,stroke:#b45309,color:#451a03
    classDef safe fill:#dcfce7,stroke:#15803d,color:#052e16
    class HIDDEN secret
    class OBS gate
    class PUB,OWN,DA safe
```

| | Operative | Double Agent |
|---|---|---|
| Own clues | 2 true clues | none |
| Real safehouse | no | yes |
| Partner | no | yes |
| Other players' roles | only a burned player's | yes, the partner's |
| Other players' thoughts | never | never |
| Whisper contents | only whispers sent or received | only whispers sent or received |

The prompt builder takes only a `PlayerView`, so prompts can't leak what the view doesn't
contain. The test wraps every player, records every view and the full prompt text, and checks
across random seeds that no foreign marker, hidden role or target ever appears.

---

## 5. Event sourcing: one log, many folds

State is never edited directly. It is rebuilt by applying events in order, so everything else
is a fold over the same log.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart LR
    LOG[("Event log<br/>game_created · phase_started · spoke<br/>whispered · burn_voted · burn_resolved<br/>raid_voted · action_rejected · game_over")]
    LOG -->|"replay()"| STATE["GameState<br/>rebuilt by every graph node"]
    LOG -->|"resume"| RES["Finish an interrupted game<br/>byte-for-byte identical, tested"]
    LOG --> SUM["analysis.summarize<br/>lies, detective score, speed"]
    LOG --> RAT["build_leaderboard<br/>ratings and stats"]
    LOG --> TERM["render.py<br/>live terminal broadcast"]
    LOG --> WEB["derive(log, cursor)<br/>the website: scrubbing = moving a cursor"]

    classDef store fill:#fef3c7,stroke:#b45309,color:#451a03
    class LOG store
```

- Events are a Pydantic discriminated union (`type` field), serialised as JSON. `game_created`
  holds the deal (board, seats, roles, target, clue hands), all reproducible from the seed.
- A saved game (`GameLog`) is `game_id`, `seed`, `seats`, `winner`, a per-seat `summary` and
  the `events`. The website's TypeScript types mirror these models.
- The puzzle generator guarantees fairness: all eight clues together point to exactly one of 12
  fictional safehouses, no Operative can solve it alone, and every Operative's clues are needed.
  Candidate checks use bitmasks so dealing is instant.

---

## 6. Providers: one player, two backends, many keys

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    P["LLMPlayer<br/>complete(messages, schema)"]
    P -->|"gemini/ models"| GM["GeminiBackend<br/>native JSON schema,<br/>120 s timeout, daily-cap detection"]
    P -->|"Groq models"| ACQ[["Key pool<br/>next key not benched<br/>for this model"]]
    ACQ -->|"key k"| CALL["Groq chat completion<br/>strict schema for gpt-oss,<br/>JSON mode for the rest"]
    ACQ -->|"all benched"| WAIT{"a key frees up<br/>within 120 s?"}
    WAIT -->|"yes: sleep"| ACQ
    WAIT -->|"no"| QE["QuotaExhaustedError<br/>save partial game,<br/>resume later with --swap"]
    CALL -->|"200"| OK["Completion<br/>text · tokens · generation time"]
    CALL -->|"400 failed generation"| SALV["salvage the JSON move<br/>from the rejected output"] --> OK
    CALL -->|"error"| RETRY["Retry, usually on another key<br/>429: bench key k as long as Groq asks<br/>401 or 403: bench key k for 24 h<br/>schema unsupported: switch to JSON mode<br/>5xx or timeout: exponential backoff"]
    RETRY --> ACQ

    classDef ok fill:#dcfce7,stroke:#15803d,color:#052e16
    classDef bad fill:#fee2e2,stroke:#b91c1c,color:#450a0a
    classDef warn fill:#fef3c7,stroke:#b45309,color:#451a03
    class OK ok
    class QE bad
    class RETRY warn
```

- Free-tier limits are per model **and** per account, so the pool benches a `(key, model)` pair,
  not a whole key. With three keys from separate accounts and a mixed table, a six-model game
  finishes in about a minute on free tiers.
- The wait time is parsed from Groq's own message ("try again in 23m26.59s"), so a key comes
  back exactly when it can serve again.
- A tournament that runs out of quota stops cleanly. The unfinished game is saved and can be
  resumed with a different model (`resume --swap old=new`); such games stay watchable but are
  excluded from ratings.

---

## 7. Tournaments and ratings

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart TB
    subgraph PLAYS["Play"]
        direction LR
        POOL["Model pool"] --> LINE["plan_lineup<br/>rotate models through seats,<br/>roles dealt by seed"]
        LINE --> PLAY["play_match"]
        PLAY --> SAVE[("data/games/*.json")]
        PLAY -.->|"quota ran out"| PART[("data/games/partial/")]
        PART -.->|"resume --swap"| PLAY
    end
    subgraph RATES["Rate · ratings.py"]
        direction LR
        FILTER{"rated?<br/>finished, all LLM,<br/>one model per seat"}
        FILTER -->|"yes"| OS["OpenSkill Plackett-Luce<br/>Operatives vs Double Agents,<br/>one rating per model and role"]
        FILTER -->|"no"| WATCH["watchable,<br/>not rated"]
        OS --> LB[("leaderboard.json")]
    end
    PLAYS -->|"every recorded game"| RATES

    classDef store fill:#fef3c7,stroke:#b45309,color:#451a03
    class SAVE,PART,LB store
```

- Lying and detecting are different skills, so each model gets two ratings: as a Double Agent
  (liar) and as an Operative (detective).
- A model holding two seats in the same team is credited once, with the average of its seats.
- Per-model stats come from the same logs: lies told (safe or false), times burned as a Double
  Agent, burn and raid accuracy, a detective read score, rule-break rate, and tokens per second.

---

## 8. Website

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart TB
    subgraph BUILDT["Build time · Vercel, on every push to main"]
        direction LR
        D1[("data/games/*.json<br/>leaderboard.json")] --> SY["sync-games.mjs<br/>keep finished games,<br/>rank by drama, write index"]
        SY --> NB["next build<br/>static export, featured<br/>replay baked into HTML"]
        NB --> OUT["Static files<br/>HTML · JS · JSON replays"]
    end
    subgraph RUNT["Run time · in the browser only"]
        direction TB
        PICK["Game picker · deep link<br/>URL hash game@move"] -->|"fetch /games/id.json"| BR
        BR["Broadcast<br/>state: log, cursor, playing,<br/>declassified, play-along picks"]
        BR -->|"derive(log, cursor)"| GV["GameView"]
        GV --> PANELS["Table · Stage · Intercept feed<br/>Board · Suspicion meters"]
        BR --> EXTRA["Key moments · Sound effects<br/>(Web Audio, synthesized)"]
    end
    BUILDT -->|"served from the Vercel CDN"| RUNT

    classDef store fill:#fef3c7,stroke:#b45309,color:#451a03
    classDef web fill:#dcfce7,stroke:#15803d,color:#052e16
    class D1 store
    class BR,GV web
```

- **The UI is a pure function of the log.** `derive(log, cursor)` replays the first `cursor`
  events; play, pause, scrubbing and jumping to a key moment only change `cursor`.
- **Spoiler control:** by default only public information shows. Declassified mode reveals
  roles, private thoughts, whisper contents and LIE stamps. Play-along mode keeps them
  hidden until the game ends, while the viewer picks the two traitors.
- **Deep links:** `/#<game>@<move>` opens any game at any moment, so a specific lie can be
  shared directly.
- **Featured game:** replays are ranked by a drama score (invented clues, wrong burns, traitor
  wins, close raids) and the top one is baked into the page so it plays with no extra request.
- **Sound** is synthesized with the Web Audio API: no audio files, off until the viewer turns
  it on, and typing sounds respect reduced-motion settings.

---

## 9. Delivery

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 300}}}%%
flowchart LR
    DEV["Owner<br/>local CLI games"] -->|"git push"| MAIN["GitHub main"]
    MAN["Actions: tournament<br/>manual only"] -->|"commits replays<br/>and leaderboard"| MAIN
    MAIN --> CI["Actions: ci<br/>ruff · pytest · bot smoke game<br/>eslint · next build"]
    MAIN --> VC["Vercel git integration<br/>auto-deploy to production"]
    VC --> LIVE["double-agent-eosin.vercel.app"]
```

- New games come only from the owner: the CLI locally, or the `tournament` workflow started by
  hand, which uses repository secrets and commits the results. There is no schedule.
- The site never calls a model API, so it holds no secrets and needs no backend.

---

## Design decisions

| Decision | Why | Trade-off |
|---|---|---|
| Replay-only static site | Visitors can't trigger rate limits or spend the shared API keys; free hosting; instant loads. | No live games on the website. |
| Event sourcing | Replays, crash-resume, analytics, ratings and the UI all come from one source of truth. | State is rebuilt from the log at every step (cheap: a game is about 50 events). |
| Engine validates, models propose | A model can never break a rule, whatever it outputs. | Needs retries with feedback and a fallback move. |
| Per-turn schema with enums | Illegal names (a burned player, a clue that doesn't exist) can't even be decoded on strict providers. | Schemas are rebuilt each turn; some providers only get JSON mode. |
| Fictional board | No model can win by knowing real-world facts from training data. | Puzzles need a generator with fairness guarantees. |
| Bench (key, model) pairs | Free-tier limits are per model per account; benching whole keys would waste capacity. | More bookkeeping in the pool. |
| Ratings per role | Lying and detecting are separate skills; one number would hide that. | Each rating needs more games to settle. |
| Exclude swapped games from ratings | A resumed game played by two models would credit one with the other's moves. | Some recorded games don't count. |

---

## Testing

| Test | What it proves |
|---|---|
| [`test_firewall.py`](../backend/tests/test_firewall.py) | Property-based (Hypothesis): across random games, no player ever sees another's thoughts, whispers, role or the target. |
| [`test_resume.py`](../backend/tests/test_resume.py) | A game interrupted mid-way and resumed from its log ends identical to the uninterrupted game. |
| [`test_puzzle.py`](../backend/tests/test_puzzle.py) | Every generated puzzle is fair (12 safehouses, the eight clues point to exactly the target, nobody can solve it alone) and a seed always deals the same puzzle. |
| [`test_key_pool.py`](../backend/tests/test_key_pool.py) | Requests rotate across keys, a rate-limited key fails over instantly, a daily cap on every key raises a quota error, and strict schemas are used only where Groq enforces them. Fakes mimic the SDK's errors. |
| [`test_salvage.py`](../backend/tests/test_salvage.py), [`test_llm_player.py`](../backend/tests/test_llm_player.py) | Rejected generations are recovered; malformed replies become retry feedback, not crashes. |
| [`test_schemas.py`](../backend/tests/test_schemas.py), [`test_turns.py`](../backend/tests/test_turns.py) | Move schemas match the view; retries, rejections and fallbacks behave. |
| [`test_ratings.py`](../backend/tests/test_ratings.py) | Role ratings, stats and the rule that swapped games are not rated. |
| [`test_games.py`](../backend/tests/test_games.py) | Full games between scripted bots finish under the rules. |
| [CI](../.github/workflows/ci.yml) | Every push: ruff lint and format check, 63 tests, a bot smoke game through the CLI, ESLint and a production build of the site. |

---

## Code map

```
backend/src/double_agent/
  engine/        pure game: rules.py, puzzle.py, events.py, state.py, views.py (firewall), logic.py
  match/         graph.py (LangGraph loop, retries), runner.py (play, resume, save logs)
  players/       llm.py (LLMPlayer), schemas.py (per-turn JSON schemas), scripted.py (bots)
  providers/     groq.py (key pool, salvage), gemini.py
  prompts.py     PlayerView -> chat messages
  lineup.py      seats, models and provider clients for a game
  tournament.py  balanced lineups, partial saves
  ratings.py     OpenSkill ratings and leaderboard
  analysis.py    per-seat stats for one game
  render.py      terminal broadcast (rich)
  cli.py         play · tournament · resume · show · leaderboard · models
frontend/
  scripts/sync-games.mjs   replays + index + leaderboard into public/
  src/lib/derive.ts        UI state = f(log, cursor)
  src/lib/moments.ts       key moments
  src/lib/sound.ts         Web Audio sound engine
  src/components/          Broadcast, Table, Stage, Feed, Board, Suspicion, LeaderboardView, ...
data/games/      recorded event logs (source of truth)
```

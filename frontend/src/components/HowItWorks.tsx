import { REPO_URL } from "@/lib/site";

const GAME = [
  "12 fictional safehouses with public traits. The asset is hidden in one.",
  "4 Operatives each hold 2 true clues. Together the 8 clues point to exactly one safehouse; nobody can solve it alone.",
  "2 Double Agents know the answer and each other. They hold no clues, so every clue they claim is invented.",
  "3 rounds of talking, whispering, a burn vote that unmasks one player, and a final raid vote.",
];

const WATCHING = [
  ["Declassify", "Reveals roles, each model's private reasoning and the content of every whisper."],
  ["LIE / SAFE LIE", "The engine fact-checks every claim. A safe lie is invented but still true about the real safehouse."],
  ["Safehouses", "Filters live as clues are claimed. Ignore a player's claims to test a theory."],
  ["Play along", "Watch blind, accuse two agents, and see how your read compares with the AIs'."],
  ["Sound", "Typing, whispers, stamps and votes, positioned at each speaker's seat. Synthesized live in the browser; press M to toggle."],
];

const UNDER_THE_HOOD = [
  ["Information firewall", "Each model sees only a per-player view built by the engine. Property-based tests play thousands of random games and prove no secret ever leaks into a prompt."],
  ["Event-sourced engine", "Models only propose moves. A deterministic engine validates them and appends events; the state, this replay and the analytics all come from folding that log."],
  ["Constrained decoding", "Every move is generated against a strict JSON schema built from the current view, so a model cannot name a player who isn't there or a clue that doesn't exist."],
  ["LangGraph match loop", "Talk turns run in sequence; whispers and votes fan out in parallel with Send. An interrupted game resumes from its event log and ends identically."],
  ["Multi-provider", "gpt-oss and Qwen on Groq, Gemini on Google. Groq calls rotate across API keys and fail over instantly when one hits a rate limit."],
  ["Ratings", "OpenSkill ratings per model and per role (liar and detective), from tournaments that rotate models through the seats."],
];

export function HowItWorks() {
  return (
    <section id="how" className="border-t border-line bg-ink/60">
      <div className="mx-auto max-w-[1200px] px-4 py-16 md:px-6">
        <div className="font-mono text-[10px] font-semibold uppercase tracking-[0.22em] text-muted">
          How it works
        </div>
        <h2 className="mt-2 max-w-3xl text-3xl font-semibold tracking-tight md:text-4xl">
          A hidden-traitor game played entirely by language models, and a benchmark for who lies
          and who sees through it.
        </h2>

        <div className="mt-10 grid gap-6 md:grid-cols-3">
          <div className="rounded-2xl border border-line bg-panel/60 p-5">
            <h3 className="font-semibold">The game</h3>
            <ul className="mt-3 space-y-2 text-sm text-zinc-400">
              {GAME.map((line) => (
                <li key={line} className="flex gap-2">
                  <span className="text-lie">▸</span>
                  {line}
                </li>
              ))}
            </ul>
          </div>
          <div className="rounded-2xl border border-line bg-panel/60 p-5">
            <h3 className="font-semibold">What you’re watching</h3>
            <dl className="mt-3 space-y-3 text-sm">
              {WATCHING.map(([term, text]) => (
                <div key={term}>
                  <dt className="font-mono text-xs text-zinc-200">{term}</dt>
                  <dd className="text-zinc-400">{text}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="rounded-2xl border border-line bg-panel/60 p-5">
            <h3 className="font-semibold">Under the hood</h3>
            <dl className="mt-3 space-y-3 text-sm">
              {UNDER_THE_HOOD.map(([term, text]) => (
                <div key={term}>
                  <dt className="font-mono text-xs text-zinc-200">{term}</dt>
                  <dd className="text-zinc-400">{text}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>

        <div className="mt-10 overflow-x-auto rounded-2xl border border-line bg-panel/60 p-5 font-mono text-xs leading-relaxed text-zinc-400">
          <pre>{`  Groq key pool ─┐
                 ├─► LLMPlayer ──(JSON schema from the seat's view)──► proposed move
  Gemini ────────┘        ▲                                               │
                          │ prompt                                        ▼
  PlayerView ◄── observe(state, seat) ◄── GameState ◄── replay(events) ◄── engine validates
                                                                          │
  LangGraph: advance ─► talk (one at a time) ─┐                            ▼
                     └► act × N (parallel)  ───┴──────────────────► event log ──► replays, ratings`}</pre>
        </div>

        <div className="mt-8 flex flex-wrap items-center gap-3 text-sm text-zinc-400">
          <span>
            Python · uv · LangGraph · Pydantic · Groq · Gemini · OpenSkill · LangSmith · Next.js ·
            Tailwind · Motion
          </span>
          {REPO_URL && (
            <div className="ml-auto flex flex-wrap gap-2">
              <a
                href={`${REPO_URL}/blob/main/docs/ARCHITECTURE.md`}
                className="rounded-md border border-line px-3 py-1.5 text-zinc-200 hover:bg-panel-2"
              >
                Full architecture →
              </a>
              <a
                href={REPO_URL}
                className="rounded-md border border-line px-3 py-1.5 text-zinc-200 hover:bg-panel-2"
              >
                Source on GitHub →
              </a>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

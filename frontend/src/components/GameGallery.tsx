import { shortModel } from "@/lib/seats";
import type { GameIndexEntry } from "@/lib/types";

/** Every recorded game as a card; the link loads it in the broadcast above. */
export function GameGallery({ games }: { games: GameIndexEntry[] }) {
  if (games.length < 2) return null;
  return (
    <section id="games" className="border-t border-line">
      <div className="mx-auto max-w-[1500px] px-4 py-12 md:px-6">
        <div className="font-mono text-[10px] font-semibold uppercase tracking-[0.22em] text-muted">
          All games
        </div>
        <h2 className="mt-2 text-2xl font-semibold tracking-tight">
          {games.length} recorded games, most dramatic first
        </h2>
        <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {games.map((game) => {
            const traitorsWon = game.winner === "double_agent";
            return (
              <a
                key={game.id}
                href={`#${game.id}`}
                className="group rounded-xl border border-line bg-panel/70 p-4 transition hover:border-zinc-500 hover:bg-panel-2"
              >
                <div className="flex items-center justify-between">
                  <span
                    className={
                      "text-sm font-semibold " + (traitorsWon ? "text-lie" : "text-op")
                    }
                  >
                    {traitorsWon ? "Double Agents win" : "Operatives win"}
                  </span>
                  <span className="font-mono text-[10px] text-muted">{game.id}</span>
                </div>
                <p className="mt-1.5 text-sm text-zinc-300">
                  {game.burned
                    ? `${game.burned} burned, ${game.burned_traitor ? "a traitor" : "but innocent"}.`
                    : "Nobody burned."}{" "}
                  {game.raid &&
                    (game.raid === game.target
                      ? `Raid on ${game.raid} hits.`
                      : `Raid on ${game.raid}; the asset was in ${game.target}.`)}
                </p>
                {!!game.false_lies && (
                  <p className="mt-1 text-xs text-lie/80">
                    {game.false_lies} invented clue{game.false_lies === 1 ? "" : "s"}
                  </p>
                )}
                <div className="mt-3 flex flex-wrap gap-1">
                  {game.models.map((model) => (
                    <span
                      key={model}
                      className="rounded border border-line px-1.5 py-0.5 font-mono text-[10px] text-zinc-400"
                    >
                      {shortModel(model)}
                    </span>
                  ))}
                </div>
                <div className="mt-3 text-xs text-muted transition group-hover:text-zinc-200">
                  Watch replay →
                </div>
              </a>
            );
          })}
        </div>
      </div>
    </section>
  );
}

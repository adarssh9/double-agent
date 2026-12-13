import { readFile } from "node:fs/promises";
import path from "node:path";
import { Broadcast } from "@/components/Broadcast";
import { GameGallery } from "@/components/GameGallery";
import { HowItWorks } from "@/components/HowItWorks";
import type { GameIndexEntry, GameLog } from "@/lib/types";

// Runs at build time: the featured replay is baked into the page so it plays instantly.
async function loadGames(): Promise<{ index: GameIndexEntry[]; first: GameLog } | null> {
  const dir = path.join(process.cwd(), "public", "games");
  try {
    const index = JSON.parse(
      await readFile(path.join(dir, "index.json"), "utf8"),
    ) as GameIndexEntry[];
    if (!index.length) return null;
    const first = JSON.parse(await readFile(path.join(dir, index[0].file), "utf8")) as GameLog;
    return { index, first };
  } catch {
    return null;
  }
}

export default async function Home() {
  const data = await loadGames();
  if (!data) {
    return (
      <main className="grid flex-1 place-items-center p-8 text-center text-zinc-400">
        <div>
          <p className="text-lg text-zinc-200">No replays yet.</p>
          <p className="mt-2 text-sm">
            Play a game with <code className="font-mono">uv run double-agent play</code>, then run{" "}
            <code className="font-mono">npm run games</code>.
          </p>
        </div>
      </main>
    );
  }
  return (
    <>
      <Broadcast games={data.index} initial={data.first} />
      <GameGallery games={data.index} />
      <HowItWorks />
    </>
  );
}

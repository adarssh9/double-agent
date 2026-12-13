import { readFile } from "node:fs/promises";
import path from "node:path";
import type { Metadata } from "next";
import { LeaderboardView } from "@/components/LeaderboardView";
import { SiteHeader } from "@/components/SiteHeader";
import type { Leaderboard } from "@/lib/types";

export const metadata: Metadata = {
  title: "Leaderboard · Double Agent",
  description: "Which AI model lies best, and which sees through it? Ratings from recorded games.",
};

async function loadBoard(): Promise<Leaderboard | null> {
  try {
    const file = path.join(process.cwd(), "public", "leaderboard.json");
    return JSON.parse(await readFile(file, "utf8")) as Leaderboard;
  } catch {
    return null;
  }
}

export default async function LeaderboardPage() {
  const board = await loadBoard();
  return (
    <div className="flex min-h-screen flex-col">
      <SiteHeader active="leaderboard" />
      {board && board.models.length ? (
        <LeaderboardView board={board} />
      ) : (
        <main className="grid flex-1 place-items-center p-8 text-center text-zinc-400">
          <p>
            No rated games yet. Run <code className="font-mono">uv run double-agent tournament</code>
            , then <code className="font-mono">npm run games</code>.
          </p>
        </main>
      )}
    </div>
  );
}

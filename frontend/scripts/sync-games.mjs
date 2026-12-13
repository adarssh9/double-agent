// Copies finished game replays from ../data/games into public/games and writes an index.
// If ../data/games doesn't exist (e.g. on a hosting build), the committed replays are kept.
// Pin replays to the top with FEATURED_GAMES=id1,id2.
import { mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const source = path.resolve(root, "..", "data", "games");
const target = path.join(root, "public", "games");
const featured = (process.env.FEATURED_GAMES ?? "").split(",").filter(Boolean);

function headline(log) {
  const burn = log.events.find((e) => e.type === "burn_resolved");
  const over = log.events.find((e) => e.type === "game_over");
  const winner = over?.winner === "operative" ? "Operatives win" : "Double Agents win";
  const burned = burn?.burned
    ? `${burn.burned} burned (${burn.role === "double_agent" ? "traitor" : "innocent"})`
    : "nobody burned";
  return `${winner} · ${burned} · ${log.game_id}`;
}

async function main() {
  let files;
  try {
    files = (await readdir(source)).filter((f) => f.endsWith(".json"));
  } catch {
    console.log(`[games] ${source} not found; keeping existing public/games`);
    return;
  }
  const logs = [];
  for (const file of files) {
    try {
      const log = JSON.parse(await readFile(path.join(source, file), "utf8"));
      if (log?.events?.at(-1)?.type === "game_over") logs.push(log);
    } catch {
      console.warn(`[games] skipping unreadable ${file}`);
    }
  }
  const withModels = logs.filter((log) => log.seats.some((seat) => seat.kind === "llm"));
  const chosen = withModels.length ? withModels : logs;
  const rank = (log) => (featured.includes(log.game_id) ? 1 : 0);
  chosen.sort((a, b) => rank(b) - rank(a) || b.created_at.localeCompare(a.created_at));

  await rm(target, { recursive: true, force: true });
  await mkdir(target, { recursive: true });
  const index = [];
  for (const log of chosen) {
    const file = `${log.game_id}.json`;
    await writeFile(path.join(target, file), JSON.stringify(log));
    index.push({
      id: log.game_id,
      file,
      created_at: log.created_at,
      winner: log.winner,
      models: [...new Set(log.seats.map((seat) => seat.model))],
      headline: headline(log),
    });
  }
  await writeFile(path.join(target, "index.json"), JSON.stringify(index, null, 2));
  console.log(`[games] ${index.length} replay(s) -> public/games`);

  try {
    const board = await readFile(path.resolve(root, "..", "data", "leaderboard.json"), "utf8");
    await writeFile(path.join(root, "public", "leaderboard.json"), board);
    console.log("[games] leaderboard -> public/leaderboard.json");
  } catch {
    console.log("[games] no ../data/leaderboard.json yet");
  }
}

await main();

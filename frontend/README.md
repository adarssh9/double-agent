# double-agent (web)

The spectator broadcast for Double Agent: a static Next.js site that replays recorded games.
See the [project README](../README.md).

```powershell
npm install
npm run dev      # http://localhost:3000 (syncs replays from ../data/games first)
npm run build    # static export in out/
npm run lint
```

| Path | What it is |
|---|---|
| `scripts/sync-games.mjs` | Copies finished replays from `../data/games` into `public/games` and writes `index.json`. Pin games to the top with `FEATURED_GAMES=id1,id2`. |
| `src/lib/derive.ts` | Rebuilds the game state from the first *n* events. The whole UI is a function of the event log, so scrubbing the timeline is just changing *n*. |
| `src/lib/clues.ts` | The clue language, ported from the Python engine. |
| `src/components/Broadcast.tsx` | Playback, keyboard shortcuts (space, arrows, D), play-along mode. |
| `src/components/Table.tsx` | The table, seats, whisper and vote lines. |
| `src/components/Feed.tsx` | The intercept feed with redacted thoughts and LIE stamps. |
| `src/components/Board.tsx` | Safehouses filtered live by the claims; distrust a player to test a theory. |

This project uses Next.js 16.5; read `node_modules/next/dist/docs/` before changing framework
code (see `AGENTS.md`).

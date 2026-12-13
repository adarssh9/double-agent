"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { derive, dwell, phaseMarkers } from "@/lib/derive";
import { cx, seatPosition, shortModel } from "@/lib/seats";
import { playEvent } from "@/lib/sfx";
import { sound, useSoundOn, useSoundPreference } from "@/lib/sound";
import type { GameIndexEntry, GameLog } from "@/lib/types";
import { SectionLabel } from "./bits";
import { Board } from "./Board";
import { Controls } from "./Controls";
import { Feed } from "./Feed";
import { Moments } from "./Moments";
import { Reveal } from "./Reveal";
import { SiteHeader } from "./SiteHeader";
import { SoundToggle, SpeakerIcon } from "./SoundToggle";
import { Suspicion } from "./Suspicion";
import { Table } from "./Table";

export function Broadcast({ games, initial }: { games: GameIndexEntry[]; initial: GameLog }) {
  const [log, setLog] = useState(initial);
  const [cursor, setCursor] = useState(1);
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [declassified, setDeclassified] = useState(true);
  const [playAlong, setPlayAlong] = useState(false);
  const [picks, setPicks] = useState<string[]>([]);
  const [tab, setTab] = useState<"board" | "suspicion">("board");
  const [dismissed, setDismissed] = useState<string | null>(null);

  const view = useMemo(() => derive(log, cursor), [log, cursor]);
  const markers = useMemo(() => phaseMarkers(log), [log]);
  const total = log.events.length;
  const picking = playAlong && !view.result;
  // In play-along mode, secrets stay classified until the reveal.
  const reveal = declassified && !picking;

  // Playback: linger on the event on screen, then show the next one.
  const delay = dwell(log.events[cursor - 1], reveal) / speed;
  useEffect(() => {
    if (!playing || cursor >= total) return;
    const id = window.setTimeout(() => setCursor((c) => Math.min(c + 1, total)), delay);
    return () => window.clearTimeout(id);
  }, [playing, cursor, total, delay]);

  // Keyboard: space = play/pause, arrows = step, D = declassify, M = sound.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (el && ["SELECT", "TEXTAREA"].includes(el.tagName)) return;
      if (e.code === "Space" && el?.tagName !== "BUTTON") {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (e.key === "ArrowRight" && el?.tagName !== "INPUT") {
        setCursor((c) => Math.min(total, c + 1));
      } else if (e.key === "ArrowLeft" && el?.tagName !== "INPUT") {
        setCursor((c) => Math.max(1, c - 1));
      } else if (e.key.toLowerCase() === "d") {
        setDeclassified((d) => !d);
      } else if (e.key.toLowerCase() === "m") {
        void sound.toggle();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [total]);

  // --- Sound ---------------------------------------------------------------------------
  const soundOn = useSoundOn();
  const soundPreference = useSoundPreference();

  // Someone who turned sound on before gets it back at their first click or key press
  // (browsers don't allow audio before one). The sound button itself and the M key handle
  // their own toggling, so they are skipped here.
  useEffect(() => {
    if (sound.preference() !== "on") return;
    const arm = (e: Event) => {
      const target = e.target as HTMLElement | null;
      if (target?.closest("[data-sound-toggle]")) return;
      if (e instanceof KeyboardEvent && e.key.toLowerCase() === "m") return;
      void sound.enable();
      window.removeEventListener("pointerdown", arm);
      window.removeEventListener("keydown", arm);
    };
    window.addEventListener("pointerdown", arm);
    window.addEventListener("keydown", arm);
    return () => {
      window.removeEventListener("pointerdown", arm);
      window.removeEventListener("keydown", arm);
    };
  }, []);

  const revealRef = useRef(reveal);
  useEffect(() => {
    revealRef.current = reveal;
  }, [reveal]);

  // Each move makes its sound. Normal playback (one step forward) also types the speech out
  // with clicks; a jump plays only where it lands, after a short pause so scrubbing is quiet.
  const lastCursor = useRef(cursor);
  const lastGame = useRef(log.game_id);
  useEffect(() => {
    const stepped = lastGame.current === log.game_id && cursor === lastCursor.current + 1;
    lastCursor.current = cursor;
    lastGame.current = log.game_id;
    if (!soundOn) return;
    sound.cancelTyping();
    const names = log.seats.map((seat) => seat.codename);
    const panOf = (seat: string | null | undefined) => {
      const index = names.indexOf(seat ?? "");
      return index < 0 ? 0 : ((seatPosition(index, names.length).x - 50) / 50) * 0.75;
    };
    const play = () =>
      playEvent(log.events[cursor - 1], { typing: stepped, revealed: revealRef.current, panOf });
    if (stepped) {
      play();
      return;
    }
    const id = window.setTimeout(play, 200);
    return () => window.clearTimeout(id);
  }, [cursor, log, soundOn]);

  // A faint hum while a game is playing.
  const humming = soundOn && playing && cursor < total;
  useEffect(() => {
    if (humming) sound.startDrone();
    else sound.stopDrone();
  }, [humming]);
  useEffect(
    () => () => {
      sound.stopDrone();
      sound.cancelTyping();
    },
    [],
  );

  /** Load a game; with `at`, open paused at that point of the timeline. */
  const start = useCallback((next: GameLog, at?: number) => {
    setLog(next);
    setCursor(at ? Math.min(Math.max(1, at), next.events.length) : 1);
    setPicks([]);
    setDismissed(null);
    setPlaying(!at);
  }, []);

  const loadGame = useCallback(
    async (id: string) => {
      const entry = games.find((g) => g.id === id);
      if (!entry) return;
      const response = await fetch(`/games/${entry.file}`);
      start((await response.json()) as GameLog);
      window.history.replaceState(null, "", `#${entry.id}`);
    },
    [games, start],
  );

  // Deep links: /#<game id> opens that replay; /#<game id>@<n> opens it paused at move n.
  // Also follows hash changes, e.g. a click in the game gallery below.
  useEffect(() => {
    const open = (fromLink: boolean) => {
      const [id, at] = window.location.hash.slice(1).split("@");
      const position = Number(at) || undefined;
      const entry = games.find((g) => g.id === id);
      if (!entry) {
        if (position && (!id || id === initial.game_id)) {
          void Promise.resolve().then(() => start(initial, position));
        }
        return;
      }
      if (fromLink) window.scrollTo({ top: 0, behavior: "smooth" });
      if (entry.id === initial.game_id) {
        void Promise.resolve().then(() => start(initial, position));
        return;
      }
      fetch(`/games/${entry.file}`)
        .then((r) => r.json())
        .then((next: GameLog) => start(next, position))
        .catch(() => {});
    };
    open(false);
    const onHash = () => open(true);
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [games, initial, start]);

  const onPick = (name: string) =>
    setPicks((p) =>
      p.includes(name) ? p.filter((n) => n !== name) : p.length >= 2 ? [p[1], name] : [...p, name],
    );

  const togglePlayAlong = () => {
    if (playAlong) {
      setPlayAlong(false);
      return;
    }
    setPlayAlong(true);
    setPicks([]);
    setCursor(1);
    setDismissed(null);
    setPlaying(true);
  };

  const showReveal = !!view.result && cursor === total && dismissed !== log.game_id;
  const models = [...new Set(log.seats.map((s) => shortModel(s.model)))];

  return (
    <div className="flex min-h-screen flex-col">
      <SiteHeader active="replays">
          {games.length > 1 && (
            <select
              value={log.game_id}
              onChange={(e) => void loadGame(e.target.value)}
              className="max-w-[16rem] rounded-md border border-line bg-panel px-2 py-1.5 text-xs text-zinc-200"
              aria-label="Choose a game"
            >
              {games.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.headline}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => setDeclassified((d) => !d)}
            disabled={picking}
            aria-pressed={reveal}
            className={cx(
              "rounded-md border px-3 py-1.5 font-mono text-xs tracking-wider transition disabled:opacity-40",
              reveal ? "border-lie/70 bg-lie/15 text-red-200" : "border-line text-zinc-300 hover:bg-panel-2",
            )}
            title="Reveal roles, private thoughts and whispers (D)"
          >
            {reveal ? "● DECLASSIFIED" : "○ CLASSIFIED"}
          </button>
          <button
            type="button"
            onClick={togglePlayAlong}
            aria-pressed={playAlong}
            className={cx(
              "rounded-md border px-3 py-1.5 text-xs font-semibold transition",
              playAlong ? "border-safe bg-safe/15 text-amber-100" : "border-line text-zinc-200 hover:bg-panel-2",
            )}
          >
            {playAlong ? "Playing along" : "Play along"}
          </button>
          <SoundToggle />
          <a href="#how" className="px-1 text-xs text-zinc-400 underline-offset-4 hover:text-zinc-100 hover:underline">
            How it works
          </a>
      </SiteHeader>

      <main className="mx-auto grid w-full max-w-[1500px] flex-1 gap-4 px-3 py-4 md:px-6 lg:grid-cols-[minmax(0,1.3fr)_minmax(340px,0.7fr)]">
        <section className="flex min-w-0 flex-col gap-4">
          <div className="relative rounded-2xl border border-line bg-panel/40 p-2 md:p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-[11px] text-muted">
              <span className="font-mono">
                game {log.game_id} · seed {log.seed}
              </span>
              <span className="font-mono">{models.join(" · ")}</span>
            </div>
            {!soundOn && soundPreference !== "off" && !picking && (
              <button
                type="button"
                data-sound-toggle
                onClick={() => void sound.toggle()}
                className="relative z-20 mx-auto mt-2 flex w-fit items-center gap-2 rounded-full border border-line bg-panel-2/90 px-4 py-1.5 text-xs whitespace-nowrap text-zinc-200 shadow-lg backdrop-blur transition hover:border-zinc-500 hover:text-white sm:absolute sm:top-9 sm:left-1/2 sm:mt-0 sm:-translate-x-1/2"
              >
                <SpeakerIcon on={false} />
                Turn on sound for the full broadcast
              </button>
            )}
            {picking && (
              <div className="mx-auto mt-2 w-fit rounded-full border border-safe/50 bg-safe/10 px-4 py-1.5 text-center text-xs text-amber-100">
                Play along: click the two agents you think are traitors ({picks.length}/2 picked).
                Secrets stay classified until the reveal.
              </div>
            )}
            <Table
              view={view}
              declassified={reveal}
              picks={picks}
              picking={picking}
              onPick={onPick}
            />
            <Moments
              log={log}
              cursor={cursor}
              revealed={reveal || !!view.result}
              onSeek={(index) => {
                setCursor(index);
                setPlaying(false);
                // Make the moment shareable: the URL now opens right here.
                window.history.replaceState(null, "", `#${log.game_id}@${index}`);
              }}
            />
          </div>

          <div className="rounded-2xl border border-line bg-panel/60 p-4">
            <div className="mb-3 flex gap-1 text-xs">
              {(["board", "suspicion"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTab(t)}
                  className={cx(
                    "rounded-md px-3 py-1.5 font-semibold capitalize",
                    tab === t ? "bg-zinc-100 text-ink" : "text-zinc-400 hover:bg-panel-2",
                  )}
                >
                  {t === "board" ? "Safehouses" : "Suspicion"}
                </button>
              ))}
            </div>
            {tab === "board" ? (
              <Board key={log.game_id} view={view} declassified={reveal} />
            ) : (
              <Suspicion view={view} declassified={reveal} />
            )}
          </div>
        </section>

        <aside className="flex min-h-[460px] flex-col rounded-2xl border border-line bg-panel/60 p-3 lg:sticky lg:top-4 lg:h-[calc(100vh-7.5rem)]">
          <div className="mb-2 flex items-center justify-between px-1">
            <SectionLabel>Intercept feed</SectionLabel>
            <span className={cx("font-mono text-[10px] tracking-widest", reveal ? "text-lie" : "text-muted")}>
              {reveal ? "DECLASSIFIED" : "CLASSIFIED"}
            </span>
          </div>
          <div className="min-h-0 flex-1">
            <Feed log={log} view={view} declassified={reveal} />
          </div>
        </aside>
      </main>

      <div className="sticky bottom-0 z-30 border-t border-line bg-ink/85 px-3 py-2.5 backdrop-blur md:px-6">
        <div className="mx-auto max-w-[1500px]">
          <Controls
            cursor={cursor}
            total={total}
            playing={playing && cursor < total}
            speed={speed}
            markers={markers}
            onToggle={() => {
              if (cursor >= total) setCursor(1);
              setPlaying((p) => (cursor >= total ? true : !p));
            }}
            onSeek={(c) => setCursor(c)}
            onSpeed={setSpeed}
          />
        </div>
      </div>

      {showReveal && (
        <Reveal
          log={log}
          view={view}
          picks={playAlong ? picks : []}
          onReplay={() => {
            setDismissed(null);
            setPicks([]);
            setCursor(1);
            setPlaying(true);
          }}
          onClose={() => setDismissed(log.game_id)}
        />
      )}
    </div>
  );
}

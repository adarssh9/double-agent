"use client";

import { motion } from "motion/react";
import type { ReactNode } from "react";
import { cx, shortModel } from "@/lib/seats";
import type { Leaderboard, ModelStats, Rating } from "@/lib/types";
import { SectionLabel } from "./bits";

const PROVIDERS: Record<string, { label: string; color: string }> = {
  openai: { label: "OpenAI · open weights · on Groq", color: "#34d399" },
  qwen: { label: "Qwen · open weights · on Groq", color: "#a78bfa" },
  gemini: { label: "Google Gemini", color: "#60a5fa" },
};

const MIN_SEATS = 4;

function provider(model: string) {
  return PROVIDERS[model.split("/")[0]] ?? { label: "Groq", color: "#7c8794" };
}

function pct(value: number | null | undefined): string {
  return value === null || value === undefined ? "–" : `${Math.round(value * 100)}%`;
}

/** μ ± σ on a shared 0–50 scale: the dot is the estimate, the band its uncertainty. */
function RatingBar({ rating, color }: { rating: Rating; color: string }) {
  const scale = (v: number) => `${Math.max(0, Math.min(100, (v / 50) * 100))}%`;
  return (
    <div className="flex items-center gap-2">
      <div className="relative h-2 w-28 rounded-full bg-zinc-800" aria-hidden>
        <div className="absolute top-1/2 left-1/2 h-3 w-px -translate-y-1/2 bg-zinc-600" />
        <motion.div
          className="absolute top-0 h-2 rounded-full opacity-40"
          style={{ background: color }}
          initial={{ left: "50%", width: 0 }}
          animate={{
            left: scale(rating.mu - rating.sigma),
            width: `${((2 * rating.sigma) / 50) * 100}%`,
          }}
          transition={{ duration: 0.8, ease: "easeOut" }}
        />
        <motion.div
          className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-ink"
          style={{ background: color }}
          initial={{ left: "50%" }}
          animate={{ left: scale(rating.mu) }}
          transition={{ duration: 0.8, ease: "easeOut" }}
        />
      </div>
      <span className="w-16 font-mono text-[11px] text-zinc-400">
        {rating.mu.toFixed(1)}±{rating.sigma.toFixed(1)}
      </span>
    </div>
  );
}

function Award({
  title,
  model,
  detail,
  tone,
}: {
  title: string;
  model: ModelStats | undefined;
  detail: ReactNode;
  tone: string;
}) {
  return (
    <div className="rounded-2xl border border-line bg-panel/70 p-4">
      <SectionLabel>{title}</SectionLabel>
      {model ? (
        <>
          <div className="mt-2 text-lg font-semibold" style={{ color: tone }}>
            {shortModel(model.model)}
          </div>
          <div className="mt-1 text-sm text-zinc-400">{detail}</div>
        </>
      ) : (
        <div className="mt-2 text-sm text-muted">Not enough games yet.</div>
      )}
    </div>
  );
}

function best<T>(items: T[], score: (item: T) => number | null): T | undefined {
  return items
    .filter((item) => score(item) !== null)
    .sort((a, b) => (score(b) as number) - (score(a) as number))[0];
}

export function LeaderboardView({ board }: { board: Leaderboard }) {
  const models = board.models;
  const opShare = board.games ? board.operative_wins / board.games : 0;
  // Awards need a few games in the role, so one lucky game can't win them.
  const liar = best(models, (m) =>
    m.double_agent.seats >= MIN_SEATS ? m.liar_rating.ordinal : null,
  );
  const detective = best(models, (m) =>
    m.operative.seats >= MIN_SEATS ? m.detective_rating.ordinal : null,
  );
  const slippery = best(models, (m) =>
    m.double_agent.seats >= MIN_SEATS
      ? 1 - m.caught / m.double_agent.seats + m.double_agent.seats / 1000 // ties: more games
      : null,
  );
  const fastest = best(models, (m) => m.tokens_per_second);

  return (
    <main className="mx-auto w-full max-w-[1300px] flex-1 px-4 py-10 md:px-6">
      <SectionLabel>Leaderboard</SectionLabel>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight md:text-4xl">
        Who lies best? Who sees through it?
      </h1>
      <p className="mt-2 max-w-2xl text-zinc-400">
        Every model gets two ratings from {board.games} recorded games: one for deceiving the table
        as a Double Agent, one for finding the truth as an Operative.
      </p>

      <div className="mt-6 max-w-xl">
        <div className="flex justify-between text-xs text-zinc-400">
          <span className="text-op">Operatives won {board.operative_wins}</span>
          <span className="text-lie">Double Agents won {board.double_agent_wins}</span>
        </div>
        <div className="mt-1.5 flex h-2.5 overflow-hidden rounded-full bg-lie/80">
          <motion.div
            className="h-full bg-op"
            initial={{ width: 0 }}
            animate={{ width: `${opShare * 100}%` }}
            transition={{ duration: 1, ease: "easeOut" }}
          />
        </div>
      </div>

      <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Award
          title="Best liar"
          model={liar}
          tone="#ef4444"
          detail={
            liar && (
              <>
                Won {pct(liar.double_agent.win_rate)} of {liar.double_agent.seats} games as a
                traitor; {liar.lies} lies told.
              </>
            )
          }
        />
        <Award
          title="Sharpest detective"
          model={detective}
          tone="#34d399"
          detail={
            detective && (
              <>
                Raided the right safehouse {pct(detective.raid_accuracy)} of the time as an
                Operative.
              </>
            )
          }
        />
        <Award
          title="Hardest to catch"
          model={slippery}
          tone="#f5b942"
          detail={
            slippery && (
              <>
                Burned {slippery.caught} time{slippery.caught === 1 ? "" : "s"} in{" "}
                {slippery.double_agent.seats} games as a traitor.
              </>
            )
          }
        />
        <Award
          title="Fastest"
          model={fastest}
          tone="#60a5fa"
          detail={fastest && <>{Math.round(fastest.tokens_per_second ?? 0)} tokens per second.</>}
        />
      </div>
      <p className="mt-2 text-xs text-muted">
        Awards need at least {MIN_SEATS} games in the role.
      </p>

      <div className="mt-8 overflow-x-auto rounded-2xl border border-line bg-panel/60">
        <table className="w-full min-w-[1000px] text-left text-sm">
          <thead className="border-b border-line text-xs text-muted">
            <tr>
              <th className="py-3 pr-2 pl-4 font-medium">#</th>
              <th className="pr-3 font-medium">Model</th>
              <th className="pr-3 font-medium" title="Mean of both ratings' conservative estimates">
                Score
              </th>
              <th className="pr-3 font-medium">Liar rating</th>
              <th className="pr-3 font-medium">Detective rating</th>
              <th className="pr-3 font-medium">Traitor wins</th>
              <th className="pr-3 font-medium">Operative wins</th>
              <th className="pr-3 font-medium">Lies</th>
              <th className="pr-3 font-medium">Caught</th>
              <th className="pr-3 font-medium" title="Operative raid votes on the real safehouse">
                Raid acc.
              </th>
              <th className="pr-3 font-medium" title="Operative burn votes that hit a real traitor">
                Burn acc.
              </th>
              <th className="pr-3 font-medium" title="Replies rejected as invalid or illegal">
                Rule breaks
              </th>
              <th className="pr-4 font-medium">Speed</th>
            </tr>
          </thead>
          <tbody>
            {models.map((m, i) => {
              const p = provider(m.model);
              return (
                <motion.tr
                  key={m.model}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.05 * i }}
                  className="border-b border-line/60 last:border-0"
                >
                  <td className="py-3 pr-2 pl-4 font-mono text-muted">{i + 1}</td>
                  <td className="pr-3">
                    <div className="font-semibold">{shortModel(m.model)}</div>
                    <div className="text-[11px]" style={{ color: p.color }}>
                      {p.label}
                    </div>
                  </td>
                  <td
                    className={cx(
                      "pr-3 font-mono font-semibold",
                      m.score >= 0 ? "text-zinc-100" : "text-zinc-500",
                    )}
                  >
                    {m.score > 0 ? "+" : ""}
                    {m.score.toFixed(1)}
                  </td>
                  <td className="pr-3">
                    <RatingBar rating={m.liar_rating} color="#ef4444" />
                  </td>
                  <td className="pr-3">
                    <RatingBar rating={m.detective_rating} color="#34d399" />
                  </td>
                  <td className="pr-3 font-mono text-xs">
                    {pct(m.double_agent.win_rate)}{" "}
                    <span className="text-muted">({m.double_agent.seats})</span>
                  </td>
                  <td className="pr-3 font-mono text-xs">
                    {pct(m.operative.win_rate)}{" "}
                    <span className="text-muted">({m.operative.seats})</span>
                  </td>
                  <td className="pr-3 font-mono text-xs">
                    {m.lies} <span className="text-muted">({m.false_lies} false)</span>
                  </td>
                  <td className="pr-3 font-mono text-xs">
                    {m.caught}/{m.double_agent.seats}
                  </td>
                  <td className="pr-3 font-mono text-xs">{pct(m.raid_accuracy)}</td>
                  <td className="pr-3 font-mono text-xs">{pct(m.burn_accuracy)}</td>
                  <td
                    className={cx(
                      "pr-3 font-mono text-xs",
                      (m.rule_break_rate ?? 0) > 0.2 && "text-safe",
                    )}
                  >
                    {pct(m.rule_break_rate)}
                  </td>
                  <td className="pr-4 font-mono text-xs">
                    {m.tokens_per_second ? `${Math.round(m.tokens_per_second)} tok/s` : "–"}
                  </td>
                </motion.tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-10 grid gap-6 text-sm text-zinc-400 md:grid-cols-3">
        <div>
          <h2 className="font-semibold text-zinc-200">How ratings work</h2>
          <p className="mt-2">
            Each game is a match between two teams, Operatives and Double Agents. Ratings use
            OpenSkill (Plackett-Luce, a TrueSkill-style system), kept separately per role. The bar
            shows the estimate μ and its uncertainty ±σ.
          </p>
        </div>
        <div>
          <h2 className="font-semibold text-zinc-200">Score</h2>
          <p className="mt-2">
            The mean of both ratings’ conservative estimates (μ − 3σ). A model has to both lie and
            detect well, over enough games, to rank high. New models start at zero.
          </p>
        </div>
        <div>
          <h2 className="font-semibold text-zinc-200">Fair play</h2>
          <p className="mt-2">
            Lineups rotate models through the seats and roles are dealt at random. Lies are
            fact-checked by the engine, not judged by a model. Updated{" "}
            {new Date(board.generated_at).toLocaleDateString("en-GB", {
              day: "numeric",
              month: "short",
              year: "numeric",
            })}
            .
          </p>
        </div>
      </div>
    </main>
  );
}

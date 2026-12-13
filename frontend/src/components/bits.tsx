"use client";

import { motion, useReducedMotion } from "motion/react";
import { useEffect, useState, type ReactNode } from "react";
import { cx, seatColor } from "@/lib/seats";
import { TYPING_CPS } from "@/lib/sfx";

const STAMP_TONES = {
  lie: "text-lie border-lie",
  safe: "text-safe border-safe",
  op: "text-op border-op",
  muted: "text-muted border-muted",
};

/** A rubber stamp that slams onto the page. */
export function Stamp({
  children,
  tone = "lie",
  className,
}: {
  children: ReactNode;
  tone?: keyof typeof STAMP_TONES;
  className?: string;
}) {
  const reduce = useReducedMotion();
  return (
    <motion.span
      initial={reduce ? false : { scale: 2.4, opacity: 0, rotate: -20 }}
      animate={{ scale: 1, opacity: 1, rotate: -7 }}
      transition={{ type: "spring", stiffness: 560, damping: 17 }}
      className={cx(
        "inline-block rounded-sm border-2 bg-ink/70 px-1.5 py-px font-mono text-[10px] font-black uppercase tracking-[0.2em]",
        STAMP_TONES[tone],
        className,
      )}
    >
      {children}
    </motion.span>
  );
}

/** Text hidden behind black bars until it is declassified. */
export function Redacted({
  text,
  revealed,
  className,
}: {
  text: string;
  revealed: boolean;
  className?: string;
}) {
  const reduce = useReducedMotion();
  if (!text) return null;
  if (!revealed) {
    const words = text.split(/\s+/).filter(Boolean);
    return (
      <p className={cx("leading-[1.75]", className)} aria-label="Classified">
        {words.slice(0, 32).map((word, i) => (
          <span
            key={i}
            className="mr-1 inline-block h-[0.8em] rounded-[2px] bg-zinc-500/30 align-middle"
            style={{ width: `${Math.max(1.1, word.length * 0.5)}em` }}
          />
        ))}
        {words.length > 32 && <span className="font-mono text-[10px] text-muted">…</span>}
      </p>
    );
  }
  return (
    <motion.p
      initial={reduce ? false : { opacity: 0, filter: "blur(6px)" }}
      animate={{ opacity: 1, filter: "blur(0px)" }}
      transition={{ duration: 0.45 }}
      className={className}
    >
      {text}
    </motion.p>
  );
}

/** Types text out. Re-key it to restart. */
export function Typewriter({
  text,
  charsPerSecond = TYPING_CPS,
}: {
  text: string;
  charsPerSecond?: number;
}) {
  const reduce = useReducedMotion();
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (reduce) return;
    const step = 2;
    const id = window.setInterval(() => {
      setCount((c) => {
        if (c >= text.length) {
          window.clearInterval(id);
          return c;
        }
        return c + step;
      });
    }, (1000 / charsPerSecond) * step);
    return () => window.clearInterval(id);
  }, [text, charsPerSecond, reduce]);
  if (reduce) return <>{text}</>;
  return (
    <>
      {text.slice(0, count)}
      {count < text.length && <span className="caret text-muted">▍</span>}
    </>
  );
}

export function ThinkingDots({ color }: { color: string }) {
  return (
    <span className="flex h-3 items-center gap-1" aria-label="thinking">
      {[0, 1, 2].map((i) => (
        <motion.span
          key={i}
          className="h-1.5 w-1.5 rounded-full"
          style={{ background: color }}
          animate={{ opacity: [0.2, 1, 0.2], y: [0, -2, 0] }}
          transition={{ duration: 1, repeat: Infinity, delay: i * 0.15 }}
        />
      ))}
    </span>
  );
}

/** An agent's codename in their seat colour. */
export function AgentName({ name, names }: { name: string | null; names: string[] }) {
  return (
    <span className="font-semibold" style={{ color: seatColor(names, name) }}>
      {name ?? "nobody"}
    </span>
  );
}

export function SectionLabel({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div
      className={cx(
        "font-mono text-[10px] font-semibold uppercase tracking-[0.22em] text-muted",
        className,
      )}
    >
      {children}
    </div>
  );
}

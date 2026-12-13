"use client";

import { cx } from "@/lib/seats";
import { sound, useSoundOn } from "@/lib/sound";

export function SpeakerIcon({ on, className }: { on: boolean; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className={cx("h-4 w-4", className)} aria-hidden>
      <path d="M4 9v6h4l5 4V5L8 9H4z" fill="currentColor" stroke="none" />
      {on ? (
        <>
          <path d="M16.5 8.5a5 5 0 0 1 0 7" strokeLinecap="round" />
          <path d="M19 6a8.5 8.5 0 0 1 0 12" strokeLinecap="round" />
        </>
      ) : (
        <path d="M17 9l5 6M22 9l-5 6" strokeLinecap="round" />
      )}
    </svg>
  );
}

/** Header button that turns sound effects on and off (also the M key). */
export function SoundToggle() {
  const on = useSoundOn();
  return (
    <button
      type="button"
      data-sound-toggle
      onClick={() => void sound.toggle()}
      aria-pressed={on}
      title="Sound effects (M)"
      className={cx(
        "flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs transition",
        on ? "border-zinc-500 bg-panel-2 text-zinc-100" : "border-line text-zinc-400 hover:bg-panel-2",
      )}
    >
      <SpeakerIcon on={on} />
      {on ? "Sound on" : "Sound off"}
    </button>
  );
}

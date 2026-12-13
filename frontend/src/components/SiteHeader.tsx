import Link from "next/link";
import type { ReactNode } from "react";
import { cx } from "@/lib/seats";
import { REPO_URL } from "@/lib/site";

const NAV = [
  { href: "/", label: "Replays", key: "replays" },
  { href: "/leaderboard", label: "Leaderboard", key: "leaderboard" },
] as const;

export function SiteHeader({
  active,
  children,
}: {
  active: (typeof NAV)[number]["key"];
  children?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line px-4 py-3 md:px-6">
      <div className="flex items-center gap-3">
        <Link
          href="/"
          className="rounded-sm bg-lie px-2 py-1 font-mono text-xs font-black tracking-[0.25em] text-white"
        >
          DOUBLE AGENT
        </Link>
        <nav className="flex items-center gap-1 text-sm">
          {NAV.map((item) => (
            <Link
              key={item.key}
              href={item.href}
              className={cx(
                "rounded-md px-2.5 py-1 transition",
                active === item.key ? "bg-panel-2 text-zinc-100" : "text-zinc-400 hover:text-zinc-100",
              )}
            >
              {item.label}
            </Link>
          ))}
          {REPO_URL && (
            <a
              href={REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="rounded-md px-2.5 py-1 text-zinc-400 transition hover:text-zinc-100"
            >
              GitHub ↗
            </a>
          )}
        </nav>
      </div>
      {children && <div className="ml-auto flex flex-wrap items-center gap-2 text-sm">{children}</div>}
    </header>
  );
}

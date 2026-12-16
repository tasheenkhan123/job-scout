import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { type NextUp as Pick, type Stage } from "@/lib/api";
import { serverGet } from "@/lib/server";
import { Avatar, matchPercent, nice } from "./ui";

// What to do next with a company, by where it is. A verb you can act on beats a status you have to decode.
const ACTION: Record<Stage, string> = {
  found: "Research them",
  unusable: "Check their site",
  researched: "Write the email",
  drafted: "Review the draft",
  approved: "Send it",
};

/**
 * "Next up": your 3 best matches that aren't approved yet, across every saved search.
 * An ASYNC SERVER COMPONENT inside <Suspense> (see app/page.tsx): the first ranking after the API starts takes
 * ~10 s while the embedding model loads, so the rest of the page is sent first and this card streams in after.
 */
export async function NextUp() {
  let picks: Pick[];
  try {
    picks = await serverGet<Pick[]>("/api/next-up?limit=3");
  } catch {
    return null; // a side card failing should not take the whole Search page down with it
  }
  if (picks.length === 0) return null;

  return (
    <section aria-labelledby="next-up">
      <SectionHead />
      <ul className="mt-4 divide-y divide-rule overflow-hidden rounded-xl border border-rule bg-sheet shadow-card">
        {picks.map((c) => (
          <li key={c.domain}>
            <Link
              href={`/companies/${encodeURIComponent(c.domain)}`}
              className="group flex items-center gap-4 px-5 py-4 transition-colors hover:bg-paper/60"
            >
              <Avatar name={c.name} />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-bold">{c.name}</span>
                <span className="block truncate text-xs text-pencil">
                  {nice(c.industry)} in {nice(c.city)}
                </span>
              </span>
              <span className="hidden text-sm font-semibold text-verdigris sm:block">{ACTION[c.stage]}</span>
              <MatchRing percent={matchPercent(c.fit)} />
              <ChevronRight size={18} aria-hidden className="shrink-0 text-pencil/50 transition-colors group-hover:text-ink" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

function SectionHead() {
  return (
    <div>
      <h2 id="next-up" className="text-xl font-bold tracking-tight">
        Next up
      </h2>
      <p className="mt-0.5 text-sm text-pencil">The companies closest to your CV that you haven&apos;t approved yet.</p>
    </div>
  );
}

/** The match % as a ring that fills up: you see "almost full" before you read the number. */
function MatchRing({ percent }: { percent: number }) {
  const r = 18;
  const around = 2 * Math.PI * r;
  return (
    <span className="relative flex h-12 w-12 shrink-0 items-center justify-center" role="img" aria-label={`${percent}% match with your CV`}>
      <svg viewBox="0 0 44 44" className="absolute inset-0 -rotate-90" aria-hidden>
        <circle cx="22" cy="22" r={r} fill="none" strokeWidth="4" className="stroke-verdigris-soft" />
        <circle
          cx="22"
          cy="22"
          r={r}
          fill="none"
          strokeWidth="4"
          strokeLinecap="round"
          strokeDasharray={`${(percent / 100) * around} ${around}`}
          className="stroke-verdigris"
        />
      </svg>
      <span aria-hidden className="text-xs font-bold tabular-nums">
        {percent}
        <span className="text-[0.625rem] text-pencil">%</span>
      </span>
    </span>
  );
}

/** What the section looks like while it streams in: the same heading, so nothing jumps when it arrives. */
export function NextUpSkeleton() {
  return (
    <section aria-busy="true">
      <SectionHead />
      <div className="mt-4 rounded-xl border border-rule bg-sheet px-5 py-6 text-sm text-pencil shadow-card">Finding your best matches…</div>
    </section>
  );
}

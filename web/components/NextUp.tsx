import Link from "next/link";
import { ChevronRight, Sparkles } from "lucide-react";
import { type NextUp as Pick, serverGet } from "@/lib/api";
import { Avatar, StagePill, matchPercent, nice } from "./ui";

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
    <section aria-labelledby="next-up" className="rounded-xl border border-rule bg-sheet">
      <header className="flex flex-wrap items-center gap-x-2 gap-y-0.5 border-b border-rule px-5 py-3.5">
        <Sparkles size={16} aria-hidden className="text-verdigris" />
        <h2 id="next-up" className="whitespace-nowrap font-bold">
          Next up
        </h2>
        <span className="basis-full text-sm text-pencil sm:basis-auto">Best matches with your CV, not approved yet</span>
      </header>
      <ul>
        {picks.map((c) => (
          <li key={c.domain} className="border-b border-rule last:border-b-0">
            <Link
              href={`/companies/${encodeURIComponent(c.domain)}`}
              className="group flex items-center gap-3 px-5 py-3 transition-colors hover:bg-paper/60"
            >
              <Avatar name={c.name} />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-bold">{c.name}</span>
                <span className="block truncate text-xs text-pencil">
                  {nice(c.industry)} in {nice(c.city)}
                </span>
              </span>
              <span className="hidden sm:block">
                <StagePill stage={c.stage} />
              </span>
              <span className="w-12 text-right text-sm font-bold tabular-nums">{matchPercent(c.fit)}%</span>
              <ChevronRight size={18} aria-hidden className="shrink-0 text-rule transition-colors group-hover:text-ink" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** What the card looks like while it streams in: the same frame, so nothing jumps when it arrives. */
export function NextUpSkeleton() {
  return (
    <div className="rounded-xl border border-rule bg-sheet px-5 py-4" aria-busy="true">
      <p className="font-bold">Next up</p>
      <p className="mt-1 text-sm text-pencil">Finding your best matches…</p>
    </div>
  );
}

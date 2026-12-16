import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { STAGE, companiesHref } from "./ui";
import { type SavedSearch } from "@/lib/api";

// The 4 stages as stops on a route. Same icons as the stage pills on every other screen.
// On the light green card; violet is only ever "approved".
const STOPS = [
  { key: "found", label: "Found", tint: "bg-sheet text-ink" },
  { key: "researched", label: "Researched", tint: "bg-sky-soft text-sky" },
  { key: "drafted", label: "Drafted", tint: "bg-verdigris text-white" },
  { key: "approved", label: "Approved", tint: "bg-stamp-soft text-stamp" },
] as const;

/**
 * One saved search (e.g. software in Bengaluru), as the one light green "folder" on the grey desk: the thing
 * you came back for. Its 4 numbers sit on a route; a stop you've reached is filled, the rest are hollow,
 * so you can see how far along you are without reading. The whole card opens the company list.
 */
export function SavedCard({ s, label, skills = [] }: { s: SavedSearch; label: string; skills?: string[] }) {
  const toResearch = s.found - s.researched;
  const nextLine =
    toResearch > 0
      ? `${toResearch} still to research`
      : s.drafted > s.approved
        ? `${s.drafted - s.approved} ${s.drafted - s.approved === 1 ? "email" : "emails"} waiting for your OK`
        : "All caught up";

  return (
    <Link
      href={companiesHref(s.city, s.industry, skills)}
      className="group relative block overflow-hidden rounded-2xl border border-verdigris/20 bg-verdigris-soft p-5 text-ink shadow-card transition-colors hover:border-verdigris/50 sm:p-7"
    >
      <Cancellation />

      <div className="relative">
        <h2 className="font-letter text-2xl font-semibold sm:text-3xl">{label}</h2>
        <p className="mt-1 text-sm text-ink/70">
          Searched {new Date(s.last_seen).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}. {nextLine}.
          {skills.length > 0 && ` Opens ranked by your ${skills.length === 1 ? "skill" : `${skills.length} skills`}.`}
        </p>
      </div>

      <ol className="relative mt-7 grid grid-cols-4">
        {STOPS.map((stop, k) => {
          const n = s[stop.key];
          const reached = n > 0;
          const nextReached = k < STOPS.length - 1 && s[STOPS[k + 1].key] > 0;
          const Icon = STAGE[stop.key].icon;
          return (
            <li key={stop.key} className="relative">
              {/* The road to the next stop: solid if you got there, dashed if not yet. */}
              {k < STOPS.length - 1 && (
                <span
                  aria-hidden
                  className={`absolute left-10 right-1 top-[17px] border-t ${nextReached ? "border-verdigris/50" : "border-dashed border-verdigris/30"}`}
                />
              )}
              <span
                aria-hidden
                className={`relative flex h-9 w-9 items-center justify-center rounded-full ${reached ? stop.tint : "border border-verdigris/30 text-verdigris/50"}`}
              >
                <Icon size={16} strokeWidth={2.25} />
              </span>
              <span className={`mt-3 block text-2xl font-bold tabular-nums sm:text-3xl ${reached ? "" : "text-ink/35"}`}>{n}</span>
              <span className="block truncate text-[0.75rem] text-ink/70 sm:text-xs">{stop.label}</span>
            </li>
          );
        })}
      </ol>

      <span className="relative mt-7 inline-flex items-center gap-2 rounded-full bg-verdigris px-4 py-2 text-sm font-semibold text-white transition-colors group-hover:bg-[#0A5551]">
        Open the list
        <ArrowRight size={15} aria-hidden className="transition-transform group-hover:translate-x-0.5" />
      </span>
    </Link>
  );
}

/** The wavy lines a post office prints over a stamp: the app's letter theme, as a faint texture. */
function Cancellation() {
  return (
    <svg aria-hidden viewBox="0 0 220 90" className="pointer-events-none absolute -right-6 top-5 w-56 text-verdigris/[0.09] sm:w-72">
      {[10, 26, 42, 58, 74].map((y) => (
        <path key={y} d={`M0 ${y} q 13.75 -9 27.5 0 t 27.5 0 t 27.5 0 t 27.5 0 t 27.5 0 t 27.5 0 t 27.5 0 t 27.5 0`} fill="none" stroke="currentColor" strokeWidth="3" />
      ))}
    </svg>
  );
}

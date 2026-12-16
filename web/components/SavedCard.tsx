import Link from "next/link";
import { ArrowRight, BadgeCheck, Building2, FileSearch, Mail, type LucideIcon } from "lucide-react";
import { companiesHref } from "./ui";
import { type SavedSearch } from "@/lib/api";

/** One saved search (e.g. edtech in Bengaluru) with how far it got. The whole card opens its company list,
 *  ranked by the picked skills when there are any. */
export function SavedCard({ s, label, skills = [] }: { s: SavedSearch; label: string; skills?: string[] }) {
  const stats: [string, number, LucideIcon, string][] = [
    ["Found", s.found, Building2, "text-pencil"],
    ["Researched", s.researched, FileSearch, "text-sky"],
    ["Drafted", s.drafted, Mail, "text-verdigris"],
    ["Approved", s.approved, BadgeCheck, "text-stamp"],
  ];
  return (
    <Link
      href={companiesHref(s.city, s.industry, skills)}
      className="group block rounded-xl border border-rule bg-sheet p-5 transition-colors hover:border-verdigris"
    >
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-lg font-bold">{label}</p>
        <span className="flex items-center gap-1 text-sm font-semibold text-verdigris">
          Open <ArrowRight size={15} aria-hidden className="transition-transform group-hover:translate-x-0.5" />
        </span>
      </div>
      <p className="text-xs text-pencil">
        Last searched {new Date(s.last_seen).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}
        {skills.length > 0 && <> · opens ranked by your {skills.length === 1 ? "skill" : `${skills.length} skills`}</>}
      </p>
      <dl className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {stats.map(([name, n, Icon, color]) => (
          <div key={name} className="rounded-lg bg-paper px-3 py-2">
            <dt className={`flex items-center gap-1 text-xs ${color}`}>
              <Icon size={13} aria-hidden />
              <span className="truncate">{name}</span>
            </dt>
            <dd className="text-xl font-bold tabular-nums">{n}</dd>
          </div>
        ))}
      </dl>
    </Link>
  );
}

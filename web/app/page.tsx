import Link from "next/link";
import { ArrowRight, BadgeCheck, Building2, FileSearch, Mail, type LucideIcon } from "lucide-react";
import { SearchSentence } from "@/components/SearchSentence";
import { companiesHref } from "@/components/ui";
import { type SavedSearch, serverGet } from "@/lib/api";

// Screen 1: Search. A server component: it reads your saved searches from the API (a quick query,
// no ranking) and sends finished HTML; only the sentence itself is interactive.
export default async function SearchPage({ searchParams }: { searchParams: Promise<{ city?: string; industry?: string }> }) {
  const params = await searchParams;
  const saved = await serverGet<SavedSearch[]>("/api/searches");
  const latest = saved[0];
  const city = params.city ?? latest?.city ?? "bengaluru";
  const industry = params.industry ?? latest?.industry ?? "software";

  return (
    <div className="pt-6">
      {/* No step trail here: this is step 1, so a trail would only say "Search". It appears from screen 2 on. */}
      <section className="pb-10 pt-6 sm:pt-10">
        <SearchSentence city={city} industry={industry} saved={saved} />
      </section>

      <section aria-labelledby="saved">
        <h2 id="saved" className="text-lg font-bold">
          Your searches
        </h2>
        {saved.length === 0 ? (
          <p className="mt-2 text-pencil">Nothing saved yet. Pick the words above and search the web to find companies.</p>
        ) : (
          <ul className="mt-4 grid gap-4 md:grid-cols-2">
            {saved.map((s) => (
              <li key={`${s.city}/${s.industry}`}>
                <SavedCard s={s} />
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function SavedCard({ s }: { s: SavedSearch }) {
  const stats: [string, number, LucideIcon, string][] = [
    ["Found", s.found, Building2, "text-pencil"],
    ["Researched", s.researched, FileSearch, "text-sky"],
    ["Drafted", s.drafted, Mail, "text-verdigris"],
    ["Approved", s.approved, BadgeCheck, "text-stamp"],
  ];
  return (
    <Link
      href={companiesHref(s.city, s.industry)}
      className="group block rounded-xl border border-rule bg-sheet p-5 transition-colors hover:border-verdigris"
    >
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-lg font-bold first-letter:uppercase">
          {s.industry} in {s.city}
        </p>
        <span className="flex items-center gap-1 text-sm font-semibold text-verdigris">
          Open <ArrowRight size={15} aria-hidden className="transition-transform group-hover:translate-x-0.5" />
        </span>
      </div>
      <p className="text-xs text-pencil">Last searched {new Date(s.last_seen).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}</p>
      <dl className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {stats.map(([label, n, Icon, color]) => (
          <div key={label} className="rounded-lg bg-paper px-3 py-2">
            <dt className={`flex items-center gap-1 text-xs ${color}`}>
              <Icon size={13} aria-hidden />
              <span className="truncate">{label}</span>
            </dt>
            <dd className="text-xl font-bold tabular-nums">{n}</dd>
          </div>
        ))}
      </dl>
    </Link>
  );
}

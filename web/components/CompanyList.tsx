"use client";

import Link from "next/link";
import { useState } from "react";
import type { CompanyRow } from "@/lib/api";
import { STAGE_DOT, STAGE_LABEL } from "./Track";

const FIT_MAX = 0.6; // scores sit between ~0.1 and ~0.55; 0.45+ is a strong match

/** The ranked list. A client component only because of the filter box: typing filters instantly, no request. */
export function CompanyList({ companies, selected, query }: { companies: CompanyRow[]; selected?: string; query: string }) {
  const [filter, setFilter] = useState("");
  const f = filter.trim().toLowerCase();
  const shown = f ? companies.filter((c) => `${c.name} ${c.domain} ${c.description}`.toLowerCase().includes(f)) : companies;

  return (
    <section aria-label="Companies">
      <input
        type="search"
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
        placeholder="Filter by name, domain or description"
        className="w-full rounded-md border border-rule bg-sheet px-3 py-2 text-sm placeholder:text-pencil focus:border-verdigris focus:outline-none"
      />
      <p className="mt-2 text-xs text-pencil">
        {shown.length === companies.length ? `${companies.length} companies` : `${shown.length} of ${companies.length}`}, best fit first.
        Large companies are hidden.
      </p>
      <ul className="mt-3 divide-y divide-rule border-y border-rule">
        {shown.map((c) => {
          const isOpen = c.domain === selected;
          return (
            <li key={c.domain}>
              <Link
                href={`/?${query}&open=${encodeURIComponent(c.domain)}`}
                scroll={false}
                aria-current={isOpen ? "true" : undefined}
                className={`grid grid-cols-[1fr_auto] gap-x-4 py-3 pl-3 pr-2 transition-colors hover:bg-sheet/70 ${
                  isOpen ? "border-l-4 border-ink bg-sheet pl-2" : "border-l-4 border-transparent"
                }`}
              >
                <span className="truncate font-semibold">{c.name}</span>
                <span className="text-right text-sm font-semibold tabular-nums">{c.fit === null ? "" : c.fit.toFixed(2)}</span>
                <span className="flex items-center gap-2 truncate text-xs text-pencil">
                  <span className={`h-2 w-2 shrink-0 rounded-full ${STAGE_DOT[c.stage]}`} />
                  {STAGE_LABEL[c.stage]}
                  <span className="truncate">{c.domain}</span>
                </span>
                <span className="mt-1.5 h-1 w-16 self-start rounded-full bg-rule" title={c.matched ? `Closest to: ${c.matched}` : "No description to score"}>
                  {c.fit !== null && <span className="block h-1 rounded-full bg-ink" style={{ width: `${Math.min(c.fit / FIT_MAX, 1) * 100}%` }} />}
                </span>
              </Link>
            </li>
          );
        })}
        {shown.length === 0 && <li className="py-6 text-sm text-pencil">Nothing matches “{filter}”. Clear the filter to see all.</li>}
      </ul>
    </section>
  );
}

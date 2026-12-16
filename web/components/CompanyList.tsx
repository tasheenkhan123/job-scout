"use client";

import Link from "next/link";
import { ChevronRight, Code, Search } from "lucide-react";
import { useState } from "react";
import type { CompanyRow, Stage } from "@/lib/api";
import { Avatar, FitBar, Pill, StagePill, sizeLabel } from "./ui";

const TABS: { id: string; label: string; stages: Stage[] | null }[] = [
  { id: "all", label: "All", stages: null },
  { id: "todo", label: "Not researched", stages: ["found", "unusable"] },
  { id: "researched", label: "Researched", stages: ["researched"] },
  { id: "drafted", label: "Draft ready", stages: ["drafted"] },
  { id: "approved", label: "Approved", stages: ["approved"] },
];

/** The ranked list. A client component because the tabs and the filter box react instantly, with no request.
 *  bySkills: ranked by the picked skills (skill_fit) instead of the CV (fit). */
export function CompanyList({ companies, bySkills = false }: { companies: CompanyRow[]; bySkills?: boolean }) {
  const [tab, setTab] = useState("all");
  const [filter, setFilter] = useState("");
  const f = filter.trim().toLowerCase();
  const stages = TABS.find((t) => t.id === tab)?.stages;
  const shown = companies.filter(
    (c) => (!stages || stages.includes(c.stage)) && (!f || `${c.name} ${c.domain} ${c.description}`.toLowerCase().includes(f)),
  );

  return (
    <section aria-label="Companies">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div role="tablist" aria-label="Show" className="no-scrollbar -mx-1 flex gap-1 overflow-x-auto px-1 pb-1">
          {TABS.map((t) => {
            const count = t.stages ? companies.filter((c) => t.stages!.includes(c.stage)).length : companies.length;
            const active = t.id === tab;
            return (
              <button
                key={t.id}
                role="tab"
                aria-selected={active}
                onClick={() => setTab(t.id)}
                className={`flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-semibold transition-colors ${
                  active ? "bg-ink text-white" : "bg-sheet text-pencil hover:text-ink"
                }`}
              >
                {t.label}
                <span className={`rounded-full px-1.5 text-xs tabular-nums ${active ? "bg-white/20" : "bg-paper"}`}>{count}</span>
              </button>
            );
          })}
        </div>
        <label className="relative lg:w-72">
          <Search size={16} aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-pencil" />
          <input
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter by name or what they do"
            aria-label="Filter companies"
            className="w-full rounded-lg border border-rule bg-sheet py-2 pl-9 pr-3 text-sm placeholder:text-pencil focus:border-verdigris focus:outline-none"
          />
        </label>
      </div>

      <ul className="mt-4 overflow-hidden rounded-xl border border-rule bg-sheet">
        {shown.map((c) => (
          <li key={c.domain} className="border-b border-rule last:border-b-0">
            <Link
              href={`/companies/${encodeURIComponent(c.domain)}`}
              className="group flex items-center gap-4 px-4 py-3.5 transition-colors hover:bg-paper/60 sm:px-5"
            >
              <Avatar name={c.name} />
              <span className="min-w-0 flex-1">
                <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="truncate font-bold">{c.name}</span>
                  <StagePill stage={c.stage} />
                  {/* A tag only when a researched tech-stack fact names the skill: a fact, never the guess. */}
                  {c.uses?.map((u) => (
                    <Pill key={u} tone="sky" icon={Code}>
                      Uses {u}
                    </Pill>
                  ))}
                </span>
                <span className="mt-0.5 block truncate text-sm text-pencil">
                  {c.description || c.domain}
                  {sizeLabel(c.size) && <span className="hidden sm:inline"> · {sizeLabel(c.size)}</span>}
                </span>
              </span>
              {bySkills ? <FitBar fit={c.skill_fit ?? null} matched={c.skill_matched} /> : <FitBar fit={c.fit} matched={c.matched} />}
              <ChevronRight size={18} aria-hidden className="hidden shrink-0 text-rule transition-colors group-hover:text-ink sm:block" />
            </Link>
          </li>
        ))}
        {shown.length === 0 && (
          <li className="px-5 py-10 text-center text-sm text-pencil">
            No companies here{f ? ` matching “${filter}”` : ""}. Try another tab{f ? " or clear the filter" : ""}.
          </li>
        )}
      </ul>
      {bySkills ? (
        <p className="mt-3 text-xs text-pencil">
          Best match with your skills first, worked out free on your laptop. For companies we haven’t researched yet, the
          match is a rough guess from a one-line description. “Uses …” tags come only from a researched tech stack, with a
          source. Large companies are hidden.
        </p>
      ) : (
        <p className="mt-3 text-xs text-pencil">
          Best match first. The match % compares what a company does with your CV (worked out free on your laptop); 75% and
          up is a strong match. Large companies are hidden.
        </p>
      )}
    </section>
  );
}

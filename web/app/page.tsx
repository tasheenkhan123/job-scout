import Link from "next/link";
import { CompanyList } from "@/components/CompanyList";
import { ResearchButton } from "@/components/ResearchButton";
import { SearchSentence } from "@/components/SearchSentence";
import { Track } from "@/components/Track";
import { type CompanyList as List, type Dossier, type Fact, domainOf, serverGet } from "@/lib/api";

// A SERVER component (no "use client"): it runs on the Next.js server, fetches from FastAPI there,
// and sends finished HTML. No loading spinner for the list, and none of this code ships to the browser.
// Everything that changes lives in the URL (?city=&industry=&open=), so a reload or a shared link
// shows the same screen, and the back button works.
export default async function CompaniesPage({
  searchParams,
}: {
  searchParams: Promise<{ city?: string; industry?: string; open?: string }>;
}) {
  const { city = "bengaluru", industry = "software", open } = await searchParams;
  const query = new URLSearchParams({ city, industry }).toString();
  const list = await serverGet<List>(`/api/companies?${query}`);
  const selected = list.companies.find((c) => c.domain === open)?.domain ?? list.companies[0]?.domain;
  const dossier = selected ? await serverGet<Dossier>(`/api/companies/${encodeURIComponent(selected)}`) : null;
  const n = list.counts;

  return (
    <>
      {/* On a phone with a company open, skip the search so the company is on screen first. */}
      <section className={`pb-8 pt-10 sm:pt-14 ${open ? "hidden lg:block" : ""}`}>
        <SearchSentence city={list.city} industry={list.industry} />
        <p className="mt-5 max-w-2xl text-lg text-pencil">
          {n.found === 0
            ? "Nothing saved for these words yet. Search the web to find some."
            : `${n.found} found. ${n.researched} researched, ${n.drafted} with a draft, ${
                n.approved ? `${n.approved} approved` : "none approved yet"
              }.`}
        </p>
      </section>

      {dossier && (
        <div className="grid gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-12">
          {/* On a phone: the list, OR the opened company (with a way back). On a wide screen: both. */}
          <div className={open ? "hidden lg:block" : ""}>
            <CompanyList companies={list.companies} selected={selected} query={query} />
          </div>
          <div className={open ? "" : "hidden lg:block"}>
            <Link href={`/?${query}`} className="link mb-4 mt-8 inline-block text-sm lg:hidden">
              All companies
            </Link>
            <DossierCard d={dossier} />
          </div>
        </div>
      )}
    </>
  );
}

function DossierCard({ d }: { d: Dossier }) {
  const { company, research } = d;
  const usable = !!research?.site_ok;
  const p = research?.profile;
  const draftHref = `/drafts/${encodeURIComponent(company.domain)}`;

  return (
    <article className="rounded-sm bg-sheet p-5 shadow-sheet sm:p-8 lg:sticky lg:top-6">
      <h2 className="text-2xl font-bold tracking-tight">{company.name}</h2>
      <p className="mt-1 text-sm text-pencil">
        <a href={company.website} target="_blank" rel="noreferrer" className="link">
          {domainOf(company.website)}
        </a>
        <span>, {company.size ?? "unknown"} size</span>
        {d.fit !== null && <span>, fit {d.fit.toFixed(2)}</span>}
      </p>
      {d.matched && <p className="mt-1 text-sm text-pencil">Closest match: “{d.matched}”.</p>}

      <div className="mt-6">
        <Track stage={d.stage} />
      </div>

      <div className="mt-7 space-y-5">
        {!research && (
          <p className="max-w-prose">{company.description || "No description yet."}</p>
        )}
        {research && !usable && (
          <p className="rounded-md bg-amber-soft px-3 py-2 text-sm text-amber">
            The website isn’t usable: {research.flags || "no reason saved"}.
          </p>
        )}
        {usable && p && (
          <>
            {p.what_they_do && (
              <div>
                <h3 className="text-sm font-semibold text-pencil">What they do</h3>
                <p className="mt-1 max-w-prose text-lg">
                  {p.what_they_do.value} <Source fact={p.what_they_do} />
                </p>
              </div>
            )}
            <FactList title="Products and services" facts={p.products} />
            <FactList title="Clients" facts={p.clients} inline />
            <FactList title="Tech stack" facts={p.tech_stack} inline />
            <p className="text-xs text-pencil">
              {research.facts_kept} facts kept, {research.facts_dropped} dropped because their quote wasn’t on the page.
              Researched {research.researched_at.slice(0, 10)}.
            </p>
          </>
        )}
      </div>

      <div className="mt-8 border-t border-rule pt-6">
        <NextStep d={d} draftHref={draftHref} />
      </div>
    </article>
  );
}

function NextStep({ d, draftHref }: { d: Dossier; draftHref: string }) {
  const domain = d.company.domain;
  if (d.stage === "found" || d.stage === "unusable") {
    return <ResearchButton domain={domain} again={d.stage === "unusable"} primary />;
  }
  const label = { researched: "Write the draft", drafted: "Review the draft", approved: "Open the approved email" }[d.stage];
  return (
    <div className="flex flex-col gap-5 sm:flex-row sm:items-start">
      <div>
        <Link href={draftHref} className={d.stage === "approved" ? "btn-stamp" : "btn-primary"}>
          {label}
        </Link>
        {d.stage === "researched" && <p className="mt-2 text-xs text-pencil">2 to 4 LLM calls, 1 to 3 minutes.</p>}
      </div>
      <ResearchButton domain={domain} again primary={false} />
    </div>
  );
}

function Source({ fact }: { fact: Fact }) {
  return (
    <a href={fact.source_url} target="_blank" rel="noreferrer" className="link whitespace-nowrap text-xs" title={fact.source_url}>
      source
    </a>
  );
}

function FactList({ title, facts, inline }: { title: string; facts?: Fact[]; inline?: boolean }) {
  if (!facts?.length) return null;
  return (
    <div>
      <h3 className="text-sm font-semibold text-pencil">{title}</h3>
      {inline ? (
        <p className="mt-1 max-w-prose">{facts.map((f) => f.value).join(", ")}</p>
      ) : (
        <ul className="mt-1 max-w-prose list-disc space-y-1 pl-5">
          {facts.slice(0, 6).map((f) => (
            <li key={f.value}>
              {f.value} <Source fact={f} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

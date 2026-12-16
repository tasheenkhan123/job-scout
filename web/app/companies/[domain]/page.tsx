import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  AtSign,
  Building2,
  Code2,
  ExternalLink,
  Globe,
  Lightbulb,
  Package,
  ShieldCheck,
  Target,
  Users,
  type LucideIcon,
} from "lucide-react";
import { ResearchButton } from "@/components/ResearchButton";
import { Track } from "@/components/Track";
import { Avatar, Pill, Trail, companiesHref, matchPercent, sizeLabel } from "@/components/ui";
import { ApiError, type Dossier, type Fact, domainOf } from "@/lib/api";
import { DEMO } from "@/lib/demo";
import { serverGet } from "@/lib/server";

// Screen 3: one company. Server component: the dossier is fetched on the server; only the
// Research button (which starts and follows a job) runs in the browser.
export default async function CompanyPage({ params }: { params: Promise<{ domain: string }> }) {
  const { domain } = await params;
  let d: Dossier;
  try {
    d = await serverGet<Dossier>(`/api/companies/${encodeURIComponent(domain)}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) {
      return (
        <section className="max-w-xl pt-14">
          <h1 className="text-2xl font-bold">{domain}</h1>
          <p className="mt-3 text-pencil">{e.message}</p>
          <Link href="/" className="link mt-6 inline-block">
            Back to search
          </Link>
        </section>
      );
    }
    throw e;
  }

  const { company, research } = d;
  const p = research?.site_ok ? research.profile : null;
  const list = companiesHref(company.city, company.industry);
  const emails = (p?.contacts ?? []).filter((c) => c.kind === "email");
  const own = emails.filter((c) => c.value.toLowerCase().endsWith("@" + company.domain) || c.value.toLowerCase().endsWith("." + company.domain));

  return (
    <div className="pt-8">
      <Trail
        steps={[
          { label: "Search", href: `/?${new URLSearchParams({ city: company.city, industry: company.industry })}` },
          { label: "Companies", href: list },
          { label: company.name },
        ]}
      />

      <header className="flex flex-wrap items-center gap-4 pb-6 pt-6">
        <Avatar name={company.name} size="lg" />
        <div className="min-w-0">
          <h1 className="text-3xl font-bold tracking-tight">{company.name}</h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm">
            <a href={company.website} target="_blank" rel="noreferrer" className="link inline-flex items-center gap-1">
              <Globe size={14} aria-hidden />
              {domainOf(company.website)}
            </a>
            {sizeLabel(company.size) && (
              <Pill tone="sky" icon={Building2}>
                {sizeLabel(company.size)}
              </Pill>
            )}
            {d.fit !== null && (
              <Pill tone="verdigris" icon={Target}>
                {matchPercent(d.fit)}% match with your CV
              </Pill>
            )}
          </div>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="space-y-6">
          <section className="rounded-xl border border-rule bg-sheet p-5 sm:p-6" aria-label="Progress">
            <Track stage={d.stage} />
            {d.matched && <p className="mt-4 text-sm text-pencil">Closest match to your CV: “{d.matched}”.</p>}
          </section>

          {!research && (
            <Card icon={Lightbulb} title="What we know so far">
              <p>{company.description || "Only the name and website. Research it to collect facts."}</p>
            </Card>
          )}
          {research && !research.site_ok && (
            <div className="flex gap-3 rounded-xl border border-amber/30 bg-amber-soft p-5 text-amber">
              <AlertTriangle size={20} aria-hidden className="shrink-0" />
              <p className="text-sm">The website isn’t usable: {research.flags || "no reason saved"}.</p>
            </div>
          )}
          {p && (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                {p.what_they_do && (
                  <Card icon={Lightbulb} title="What they do" wide>
                    <p className="text-lg">
                      {p.what_they_do.value} <Source fact={p.what_they_do} />
                    </p>
                  </Card>
                )}
                {!!p.products?.length && (
                  <Card icon={Package} title="Products and services" wide>
                    <ul className="space-y-2">
                      {p.products.slice(0, 6).map((f) => (
                        <li key={f.value} className="flex gap-2">
                          <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-verdigris" aria-hidden />
                          <span>
                            {f.value} <Source fact={f} />
                          </span>
                        </li>
                      ))}
                    </ul>
                  </Card>
                )}
                {!!p.clients?.length && (
                  <Card icon={Users} title="Clients">
                    <Chips facts={p.clients} tone="bg-sky-soft text-sky" />
                  </Card>
                )}
                {!!p.tech_stack?.length && (
                  <Card icon={Code2} title="Tech stack">
                    <Chips facts={p.tech_stack} tone="bg-paper text-ink" />
                  </Card>
                )}
              </div>
              <p className="flex items-center gap-2 text-sm text-pencil">
                <ShieldCheck size={16} aria-hidden className="text-verdigris" />
                {research!.facts_kept} facts, each quoted from their site and checked by code; {research!.facts_dropped} dropped.
                Researched {research!.researched_at.slice(0, 10)}.
              </p>
            </>
          )}
        </div>

        {/* order-first: on a phone the next step comes right under the name, not after every fact. */}
        <aside className="order-first space-y-4 lg:sticky lg:top-6 lg:order-none lg:self-start">
          <NextStep d={d} />
          {p && (
            <Card icon={AtSign} title="Who to write to">
              {DEMO ? (
                <p className="text-sm text-pencil">Contact addresses are left out of this demo.</p>
              ) : own.length ? (
                <ul className="space-y-1">
                  {own.map((e) => (
                    <li key={e.value} className="font-semibold">
                      {e.value}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-pencil">No address on their own domain. Check their contact page.</p>
              )}
            </Card>
          )}
        </aside>
      </div>
    </div>
  );
}

function NextStep({ d }: { d: Dossier }) {
  const domain = d.company.domain;
  const draft = `/drafts/${encodeURIComponent(domain)}`;
  if (d.stage === "found" || d.stage === "unusable") {
    return (
      <section className="rounded-xl border-2 border-verdigris/30 bg-sheet p-5">
        <h2 className="font-bold">Next: research it</h2>
        <p className="mb-4 mt-1 text-sm text-pencil">Collect facts from their website, each with a source you can check.</p>
        <ResearchButton domain={domain} again={d.stage === "unusable"} primary />
      </section>
    );
  }
  if (DEMO) {
    // No link to the draft screen: her letters quote her CV, so they stay on her laptop.
    const step = d.stage === "researched" ? "Next: write the email" : d.stage === "approved" ? "Email approved" : "Email drafted";
    return (
      <section className="rounded-xl border-2 border-verdigris/30 bg-sheet p-5">
        <h2 className="font-bold">{step}</h2>
        <p className="mt-1 text-sm text-pencil">Drafts are private in this demo. In the local app, an LLM writes the email from these facts and checks it.</p>
        <div className="mt-5 border-t border-rule pt-4">
          <ResearchButton domain={domain} again primary={false} />
        </div>
      </section>
    );
  }
  const copy = {
    researched: ["Next: write the email", "2 to 4 LLM calls, about 1 to 3 minutes.", "Write the email"],
    drafted: ["Next: review the email", "Edit it, check it, then approve it.", "Open the email"],
    approved: ["Approved", "Copy it into your own email when you’re ready.", "Open the email"],
  }[d.stage];
  return (
    <section className={`rounded-xl border-2 bg-sheet p-5 ${d.stage === "approved" ? "border-stamp/30" : "border-verdigris/30"}`}>
      <h2 className="font-bold">{copy[0]}</h2>
      <p className="mb-4 mt-1 text-sm text-pencil">{copy[1]}</p>
      <Link href={draft} className={`${d.stage === "approved" ? "btn-stamp" : "btn-primary"} w-full`}>
        {copy[2]} <ArrowRight size={16} aria-hidden />
      </Link>
      <div className="mt-5 border-t border-rule pt-4">
        <ResearchButton domain={domain} again primary={false} />
      </div>
    </section>
  );
}

function Card({ icon: Icon, title, children, wide }: { icon: LucideIcon; title: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <section className={`rounded-xl border border-rule bg-sheet p-5 ${wide ? "sm:col-span-2" : ""}`}>
      <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-pencil">
        <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-verdigris-soft text-verdigris">
          <Icon size={15} aria-hidden />
        </span>
        {title}
      </h2>
      {children}
    </section>
  );
}

function Chips({ facts, tone }: { facts: Fact[]; tone: string }) {
  return (
    <div className="flex flex-wrap gap-2">
      {facts.map((f) => (
        <a
          key={f.value}
          href={f.source_url}
          target="_blank"
          rel="noreferrer"
          title={`Source: ${f.source_url}`}
          className={`rounded-full px-3 py-1 text-sm font-semibold transition-opacity hover:opacity-80 ${tone}`}
        >
          {f.value}
        </a>
      ))}
    </div>
  );
}

function Source({ fact }: { fact: Fact }) {
  return (
    <a href={fact.source_url} target="_blank" rel="noreferrer" title={fact.source_url} className="link inline-flex items-center gap-0.5 whitespace-nowrap text-xs">
      source <ExternalLink size={11} aria-hidden />
    </a>
  );
}

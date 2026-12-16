import Link from "next/link";
import { CompanyList } from "@/components/CompanyList";
import { Trail } from "@/components/ui";
import { type CompanyList as List } from "@/lib/api";
import { serverGet } from "@/lib/server";

// Screen 2: the companies saved for one search, best fit first. The search words live in the URL
// (/companies?city=bengaluru&industry=software&skills=python,java), so a refresh or the back button shows
// the same list. With skills, the list is ranked by those skills; without, by your CV.
export default async function CompaniesPage({
  searchParams,
}: {
  searchParams: Promise<{ city?: string; industry?: string; skills?: string }>;
}) {
  const { city = "bengaluru", industry = "software", skills = "" } = await searchParams;
  const q = new URLSearchParams({ city, industry, ...(skills ? { skills } : {}) });
  const list = await serverGet<List>(`/api/companies?${q}`);
  const n = list.counts;
  const picked = list.skills.map((s) => s.slug).join(",");
  const back = `/?${new URLSearchParams({ city: list.city, industry: list.industry, ...(picked ? { skills: picked } : {}) })}`;
  const cvOnly = `/companies?${new URLSearchParams({ city: list.city, industry: list.industry })}`;

  return (
    <div className="pt-8">
      <Trail steps={[{ label: "Search", href: back }, { label: "Companies" }]} />
      <header className="pb-6 pt-6">
        <h1 className="text-3xl font-bold tracking-tight">
          Small <span className="text-verdigris">{list.industry}</span> companies in <span className="text-verdigris">{list.city}</span>
        </h1>
        <p className="mt-2 text-pencil">
          {n.found === 0
            ? "Nothing saved for these words yet."
            : `${n.found} found, ${n.researched} researched, ${n.drafted} with a draft, ${n.approved ? `${n.approved} approved` : "none approved yet"}.`}
        </p>
        {list.skills.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
            <span className="font-semibold">Ranked by your skills:</span>
            {list.skills.map((s) => (
              <span key={s.slug} className="rounded-full bg-verdigris-soft px-2.5 py-0.5 text-xs font-semibold text-verdigris">
                {s.label}
              </span>
            ))}
            <Link href={cvOnly} className="text-sm font-semibold text-verdigris hover:underline">
              Rank by my CV instead
            </Link>
            <p className="w-full text-xs text-pencil">
              For companies not researched yet, the match is a rough guess from a one-line description.
            </p>
          </div>
        )}
      </header>
      {n.found === 0 ? (
        <Link href={back} className="btn-primary">
          Go back and search the web
        </Link>
      ) : (
        <CompanyList companies={list.companies} bySkills={list.skills.length > 0} />
      )}
    </div>
  );
}

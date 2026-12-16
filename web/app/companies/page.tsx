import Link from "next/link";
import { CompanyList } from "@/components/CompanyList";
import { Trail } from "@/components/ui";
import { type CompanyList as List, serverGet } from "@/lib/api";

// Screen 2: the companies saved for one search, best fit first. The search words live in the URL
// (/companies?city=bengaluru&industry=software), so a refresh or the back button shows the same list.
export default async function CompaniesPage({ searchParams }: { searchParams: Promise<{ city?: string; industry?: string }> }) {
  const { city = "bengaluru", industry = "software" } = await searchParams;
  const list = await serverGet<List>(`/api/companies?${new URLSearchParams({ city, industry })}`);
  const n = list.counts;
  const back = `/?${new URLSearchParams({ city: list.city, industry: list.industry })}`;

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
      </header>
      {n.found === 0 ? (
        <Link href={back} className="btn-primary">
          Go back and search the web
        </Link>
      ) : (
        <CompanyList companies={list.companies} />
      )}
    </div>
  );
}

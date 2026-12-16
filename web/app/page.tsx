import { Suspense } from "react";
import { HowItWorks } from "@/components/HowItWorks";
import { NextUp, NextUpSkeleton } from "@/components/NextUp";
import { SearchSentence } from "@/components/SearchSentence";
import { type SavedSearch, type Skill } from "@/lib/api";
import { serverGet } from "@/lib/server";

type Params = { city?: string; industry?: string; skills?: string };

// Screen 1: Search. A server component: it reads your saved searches and the skills list from the API (both
// quick, no ranking) and hands them to the form. "Next up" needs the ranking, so it streams in on its own.
export default async function SearchPage({ searchParams }: { searchParams: Promise<Params> }) {
  const params = await searchParams;
  // Promise.all: the two requests run at the same time instead of one after the other.
  const [saved, skillOptions] = await Promise.all([serverGet<SavedSearch[]>("/api/searches"), serverGet<Skill[]>("/api/skills")]);
  const latest = saved[0];
  const city = params.city ?? latest?.city ?? "bengaluru";
  const industry = params.industry ?? latest?.industry ?? "software";
  const known = new Set(skillOptions.map((s) => s.slug));
  const skills = (params.skills ?? "").split(",").filter((s) => known.has(s)); // ignore a mistyped URL

  return (
    <div className="pt-6">
      {/* No step trail here: this is step 1, so a trail would only say "Search". It appears from screen 2 on. */}
      <section className="pb-10 pt-6 sm:pt-10">
        <SearchSentence city={city} industry={industry} saved={saved} skills={skills} skillOptions={skillOptions} />
      </section>
      <div className="max-w-4xl space-y-10 pb-12">
        <Suspense fallback={<NextUpSkeleton />}>
          <NextUp />
        </Suspense>
        <HowItWorks />
      </div>
    </div>
  );
}

import { SearchSentence } from "@/components/SearchSentence";
import { type SavedSearch, serverGet } from "@/lib/api";

// Screen 1: Search. A server component: it reads your saved searches from the API (a quick query,
// no ranking) and hands them to the form, which shows the card for the industry + city you picked.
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
    </div>
  );
}

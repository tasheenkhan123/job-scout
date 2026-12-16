"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { JobStatus } from "./JobStatus";
import { useJob } from "./useJob";

/**
 * The search bar is a sentence: "Small [software] companies in [bengaluru]".
 * Pressing Enter only SHOWS what's saved for those words (free, instant: it's just the URL).
 * "Search the web" runs Phase 1 again for them (paid: LLM calls, a few minutes) as a background job.
 */
export function SearchSentence({ city, industry }: { city: string; industry: string }) {
  const router = useRouter();
  const [c, setC] = useState(city);
  const [i, setI] = useState(industry);
  const target = `${c.trim().toLowerCase()}/${i.trim().toLowerCase()}`;
  const search = useJob("search", target, () => router.refresh()); // new rows: re-run the server component
  const shown = c.trim().toLowerCase() === city && i.trim().toLowerCase() === industry;

  function show(e: React.FormEvent) {
    e.preventDefault();
    const q = new URLSearchParams({ city: c.trim().toLowerCase(), industry: i.trim().toLowerCase() });
    router.push(`/?${q}`);
  }

  const word =
    // field-sizing: content = the input grows and shrinks with its text, so the sentence reads naturally.
    "mx-1.5 min-w-[3ch] max-w-full border-b-2 border-ink/25 bg-transparent font-extrabold text-verdigris outline-none transition-colors [field-sizing:content] focus:border-verdigris";
  return (
    <form onSubmit={show}>
      <h1 className="text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
        Small
        <label className="sr-only" htmlFor="industry">Industry</label>
        <input id="industry" value={i} onChange={(e) => setI(e.target.value)} size={Math.max(i.length, 4)} className={word} />
        companies in
        <label className="sr-only" htmlFor="city">City</label>
        <input id="city" value={c} onChange={(e) => setC(e.target.value)} size={Math.max(c.length, 4)} className={word} />
      </h1>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {!shown && (
          <button type="submit" className="btn-primary">
            Show saved companies
          </button>
        )}
        <button
          type="button"
          className="btn-quiet"
          disabled={search.running || !c.trim() || !i.trim()}
          onClick={() => search.start("/api/searches", { city: c, industry: i })}
        >
          {search.running ? "Searching the web…" : "Search the web for more"}
        </button>
        <span className="text-xs text-pencil">OpenStreetMap plus about 5 LLM calls; a few minutes.</span>
      </div>
      <JobStatus job={search.job} startError={search.startError} />
    </form>
  );
}

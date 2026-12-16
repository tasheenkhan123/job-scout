"use client";

import { ChevronDown, Globe, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { type SavedSearch, type Skill } from "@/lib/api";
import { DEMO, DEMO_NOTE } from "@/lib/demo";
import { SavedCard } from "./SavedCard";
import { SkillsPicker } from "./SkillsPicker";
import { companiesHref, inSentence, nice } from "./ui";
import { JobStatus } from "./JobStatus";
import { useJob } from "./useJob";

// Ideas offered in the dropdowns under "Not searched yet". Anything you've already searched is listed first.
// After what you have searched (software, edtech): 4 fields that hire a lot of CS / IT / AI students in Bengaluru.
const IDEA_INDUSTRIES = ["software", "edtech", "ai", "fintech", "saas", "cybersecurity"];
const IDEA_CITIES = ["bengaluru", "pune", "hyderabad", "chennai"];
const OTHER = "__other__";

/**
 * Screen 1. Two dropdowns (Industry, City) fill in the sentence "Small [edtech] companies in [Bengaluru]".
 * "Show companies" opens what's saved for that pair (free, instant).
 * "Search the web" (or Enter in a typed box) runs Phase 1 again (paid: a few LLM calls) as a background job,
 * then says how many new companies it found.
 */
export function SearchSentence({
  city,
  industry,
  saved,
  skills,
  skillOptions,
}: {
  city: string;
  industry: string;
  saved: SavedSearch[];
  skills: string[];
  skillOptions: Skill[];
}) {
  const router = useRouter();
  const [c, setC] = useState(city);
  const [i, setI] = useState(industry);
  const [picked, setPicked] = useState(skills);
  const cityN = c.trim().toLowerCase();
  const industryN = i.trim().toLowerCase();
  // When a search finishes we stay here: the status line says how many new companies it found, and
  // router.refresh() updates the "Your searches" cards. Jumping straight to the list hid that result.
  const search = useJob("search", `${cityN}/${industryN}`, () => router.refresh());

  const usedCities = [...new Set(saved.map((s) => s.city))];
  const usedIndustries = [...new Set(saved.map((s) => s.industry))];
  const match = saved.find((s) => s.city === cityN && s.industry === industryN);

  // Keep the picks in the URL (/?city=…&industry=…&skills=python,java), so a refresh or a shared link shows
  // the same thing. replaceState, not router.push: it changes the address only, with no server round trip
  // and no new Back-button entry per click. Next.js keeps its router in step with it.
  useEffect(() => {
    if (!cityN || !industryN) return;
    const q = new URLSearchParams({ city: cityN, industry: industryN, ...(picked.length ? { skills: picked.join(",") } : {}) });
    window.history.replaceState(null, "", `/?${q}`);
  }, [cityN, industryN, picked]);

  // One function for the button AND for Enter in a typed box, so both do exactly the same thing.
  const canSearch = !DEMO && !search.running && !!cityN && !!industryN;
  function runSearch() {
    if (canSearch) search.start("/api/searches", { city: cityN, industry: industryN });
  }

  function show(e: React.FormEvent) {
    e.preventDefault();
    if (cityN && industryN) router.push(companiesHref(cityN, industryN, picked));
  }

  return (
    <form onSubmit={show}>
      {/* The sentence is now just a read-out of the two dropdowns: one place to change things, not two. */}
      {/* Two tones, like the "Job Scout" logo: the fixed words in ink, the two words you pick (industry and
          city) in verdigris, so they change colour-for-colour with the dropdowns. Only colour, no highlighter
          behind it (she found the swipe distracting; coloured words that match the logo are fine). */}
      <h1 className="text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
        Small <span className="text-verdigris">{industryN ? inSentence(industryN) : "…"}</span> companies in{" "}
        <span className="text-verdigris">{cityN ? nice(cityN) : "…"}</span>
      </h1>

      {/* A job-board style filter row: two single-choice dropdowns and one multi-select. The search button is the
          4th grid item, so it drops under Industry on a wide screen, and after all three pickers on a phone. */}
      <div className="mt-6 grid max-w-4xl gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1.4fr]">
        <Picker label="Industry" value={i} onChange={setI} onEnter={runSearch} used={usedIndustries} ideas={IDEA_INDUSTRIES} placeholder="e.g. robotics, then Enter" />
        <Picker label="City" value={c} onChange={setC} onEnter={runSearch} used={usedCities} ideas={IDEA_CITIES} placeholder="e.g. mumbai, then Enter" />
        {/* <fieldset disabled> is plain HTML: it switches off every button and box inside it at once. */}
        <fieldset disabled={DEMO} className="min-w-0 disabled:opacity-50 sm:col-span-2 lg:col-span-1">
          <SkillsPicker options={skillOptions} value={picked} onChange={setPicked} />
        </fieldset>
        <button
          type="button"
          className="btn-primary w-full rounded-lg py-3 text-base shadow-sheet"
          disabled={!canSearch}
          onClick={runSearch}
        >
          <Globe size={17} aria-hidden />
          {search.running ? "Searching the web…" : match ? "Search the web for more" : "Search the web"}
        </button>
      </div>
      {DEMO && (
        <p className="mt-3 max-w-4xl text-sm text-pencil">
          {DEMO_NOTE}: searching the web calls an LLM, and ranking by skills runs a model on the laptop. Pick a saved search below.
        </p>
      )}
      <JobStatus job={search.job} startError={search.startError} />

      {/* Only the search you picked: its card opens the company list. Not searched yet = an empty card. */}
      <div className="mt-8 max-w-4xl">
        {match ? (
          <SavedCard s={match} label={`${nice(industryN)} in ${nice(cityN)}`} skills={picked} />
        ) : (
          cityN &&
          industryN && (
            <div className="rounded-xl border border-dashed border-rule px-5 py-6">
              <p className="font-bold">
                {nice(industryN)} in {nice(cityN)}: not searched yet
              </p>
              <p className="mt-1 text-sm text-pencil">
                {DEMO ? "This demo only has the saved searches. Pick one from the dropdowns." : "Press “Search the web” to find companies for it."}
              </p>
            </div>
          )
        )}
      </div>
    </form>
  );
}

/**
 * A native <select> styled like a modern dropdown. Native = keyboard, screen readers and the phone's own
 * picker all work for free. The last option, "Other", swaps it for a text box so you can type a new word.
 */
function Picker({
  label,
  value,
  onChange,
  onEnter,
  used,
  ideas,
  placeholder,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  onEnter: () => void;
  used: string[];
  ideas: string[];
  placeholder: string;
}) {
  const v = value.trim().toLowerCase(); // the raw text is kept, so you can type spaces ("new delhi")
  const fresh = ideas.filter((x) => !used.includes(x));
  const listed = v === "" || used.includes(v) || fresh.includes(v);
  const [typing, setTyping] = useState(!listed);
  const box =
    "w-full rounded-lg border border-rule bg-sheet px-4 py-3 text-base text-ink outline-none transition-colors hover:border-pencil focus:border-verdigris focus:ring-2 focus:ring-verdigris/20";
  const id = `pick-${label.toLowerCase()}`;

  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">
        {label}
      </label>
      {typing ? (
        <div className="relative">
          <input
            id={id}
            autoFocus
            value={value}
            placeholder={placeholder}
            onChange={(e) => onChange(e.target.value)}
            // Enter = search the web now. keydown fires once per press, not per letter typed.
            // preventDefault stops the form from also submitting (that would open the company list).
            // isComposing: Enter that only confirms a word in a phone/IME keyboard is not "go".
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                e.preventDefault();
                onEnter();
              }
            }}
            enterKeyHint="search"
            className={`${box} pr-11`}
          />
          <button
            type="button"
            aria-label={`Back to the ${label.toLowerCase()} list`}
            title="Back to the list"
            onClick={() => {
              setTyping(false);
              onChange(used[0] ?? fresh[0] ?? "");
            }}
            className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-pencil hover:bg-paper hover:text-ink"
          >
            <X size={16} aria-hidden />
          </button>
        </div>
      ) : (
        <div className="relative">
          <select
            id={id}
            value={v}
            onChange={(e) => {
              if (e.target.value === OTHER) {
                setTyping(true);
                onChange("");
              } else onChange(e.target.value);
            }}
            className={`${box} cursor-pointer appearance-none pr-11`}
          >
            {used.length > 0 && (
              <optgroup label="Already searched">
                {used.map((x) => (
                  <option key={x} value={x}>
                    {nice(x)}
                  </option>
                ))}
              </optgroup>
            )}
            {fresh.length > 0 && (
              <optgroup label="Not searched yet">
                {fresh.map((x) => (
                  <option key={x} value={x}>
                    {nice(x)}
                  </option>
                ))}
              </optgroup>
            )}
            <option value={OTHER}>Other (type your own)…</option>
          </select>
          <ChevronDown size={18} aria-hidden className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-pencil" />
        </div>
      )}
    </div>
  );
}

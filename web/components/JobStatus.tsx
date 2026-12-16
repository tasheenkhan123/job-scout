"use client";

import { type Job } from "@/lib/api";
import { SearchProgress, clock, looksLikeSlowNetwork } from "./SearchProgress";

// Plain words only. The step-by-step log and token counts still exist (GET /api/jobs, and the API's
// console) for debugging, but the person using the app only needs "what's happening" and "how long".
const VERB: Record<Job["kind"], string> = {
  research: "Reading their website… usually under a minute",
  draft: "Writing your email… 1 to 3 minutes",
  recheck: "Checking the email again…",
  search: "Searching the web for companies…", // not shown: a search gets the step list (SearchProgress)
};
const DONE: Record<Job["kind"], string> = {
  research: "Research done",
  draft: "Email written",
  recheck: "Checked again",
  search: "Search finished",
};

/** What a job is doing right now, or how it ended. */
export function JobStatus({ job, startError }: { job: Job | null; startError?: string | null }) {
  if (startError) return <p className="mt-3 rounded-md bg-amber-soft px-3 py-2 text-sm text-amber">{startError}</p>;
  if (!job) return null;
  const running = job.state === "queued" || job.state === "running";
  // A search takes minutes, so it gets a live checklist + clock instead of one line (see SearchProgress).
  if (job.kind === "search" && running) return <SearchProgress job={job} />;
  return (
    <p
      aria-live="polite"
      className={`mt-3 rounded-md px-3 py-2 text-sm font-semibold ${job.state === "error" ? "bg-amber-soft text-amber" : "border border-rule bg-paper/60"}`}
    >
      {running && <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-verdigris align-middle" />}
      {job.state === "queued" && "Waiting for the job before it to finish…"}
      {job.state === "running" && VERB[job.kind]}
      {job.state === "done" && (job.kind === "search" ? searchResult(job) : DONE[job.kind])}
      {job.state === "error" && (job.kind === "search" ? searchFailed(job) : `Something went wrong: ${job.error}`)}
    </p>
  );
}

/** "Search finished: 3 new companies (32 already in your list)". Said out loud, because a search that finds
 *  nothing new otherwise looks like it did nothing. */
function searchResult(job: Job) {
  const r = (job.result ?? {}) as { new?: number; updated?: number };
  const n = r.new ?? 0;
  const known = r.updated ?? 0;
  const took = job.cost ? ` in ${clock(job.cost.seconds)}` : "";
  const slow = looksLikeSlowNetwork(job.log) ? ". Many websites didn't answer, so the internet may be slow: try again later for more" : "";
  return `Search finished${took}: ${n} new ${n === 1 ? "company" : "companies"}${known ? ` (${known} already in your list)` : ""}${slow}`;
}

/** No "APIConnectionError: …" on the page: say what happened and what to do. (The raw error stays in the job.) */
function searchFailed(job: Job) {
  const net = /connect|timeout|network/i.test(job.error ?? "");
  return net
    ? "The search stopped: the internet connection dropped. Check it and try again."
    : "The search stopped before it finished. Try again in a minute.";
}

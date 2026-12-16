"use client";

import { type Job, costLine } from "@/lib/api";

const VERB: Record<Job["kind"], string> = {
  research: "Researching",
  draft: "Writing and judging the draft",
  recheck: "Asking the judge again",
  search: "Searching",
};
const DONE: Record<Job["kind"], string> = {
  research: "Researched",
  draft: "Draft written",
  recheck: "Checked again",
  search: "Search finished",
};

/** What a job is doing right now, its last log lines, and afterwards what it cost. */
export function JobStatus({ job, startError }: { job: Job | null; startError?: string | null }) {
  if (startError) return <p className="mt-3 rounded-md bg-amber-soft px-3 py-2 text-sm text-amber">{startError}</p>;
  if (!job) return null;
  const running = job.state === "queued" || job.state === "running";
  return (
    <div className="mt-3 rounded-md border border-rule bg-paper/60 px-3 py-2" aria-live="polite">
      <p className={`text-sm font-semibold ${job.state === "error" ? "text-amber" : ""}`}>
        {running && <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-verdigris align-middle" />}
        {job.state === "queued" && "Waiting for the job before it to finish"}
        {job.state === "running" && `${VERB[job.kind]}…`}
        {job.state === "done" && DONE[job.kind]}
        {job.state === "error" && `Stopped: ${job.error}`}
        {job.cost && <span className="ml-2 font-normal text-pencil">{costLine(job.cost)}</span>}
      </p>
      {job.log.length > 0 && (
        <details open={running} className="mt-1">
          <summary className="cursor-pointer text-xs text-pencil">Log ({job.log.length} lines)</summary>
          <pre className="mt-1 max-h-48 overflow-auto whitespace-pre-wrap text-xs leading-5 text-pencil">
            {(running ? job.log.slice(-8) : job.log).join("\n")}
          </pre>
        </details>
      )}
    </div>
  );
}

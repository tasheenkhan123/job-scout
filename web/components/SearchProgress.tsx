"use client";

import { CheckCircle2, Circle, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { type Job } from "@/lib/api";
import { nice } from "./ui";

/**
 * A web search, shown as 3 plain steps that tick themselves off, a thin bar and a running clock.
 * Why not a spinner: a search takes minutes, and a spinner looks the same at second 5 and at minute 5,
 * so you can't tell "working" from "stuck". Named steps + a clock show it is moving.
 *
 * Only what YOU care about: finding companies, checking they are real, saving them. How it finds them (map
 * servers, AI calls, retries, duplicates) stays in the job log for debugging, never on the page.
 *
 * The steps are read from the job's log: the lines job_scout/companies/finder.py prints at each stage.
 * (tests/test_search_log.py pins those lines, so rewording one there fails a test instead of silently
 * freezing a step here.) This file is the ONE place that maps the internal stages to the friendly ones.
 */

type Status = "pending" | "running" | "done";
type Step = { label: string; status: Status; detail?: string };

/** The last log line matching `re`, as its match (so we can read the numbers in it). */
function last(log: string[], re: RegExp) {
  for (let k = log.length - 1; k >= 0; k--) {
    const m = log[k].trim().match(re);
    if (m) return m;
  }
  return null;
}

/** How the website check went: "-> 21 load (86 dead: …)" -> { live: 21, dead: 86 }. */
export function siteCheck(log: string[]) {
  const m = last(log, /^-> (\d+) load \((\d+) dead/);
  return m ? { live: Number(m[1]), dead: Number(m[2]) } : null;
}

/** Most sites "dead" at once is almost never the sites: it's the connection. Real searches lose ~5%. */
export function looksLikeSlowNetwork(log: string[]) {
  const c = siteCheck(log);
  return !!c && c.live + c.dead >= 20 && c.dead > c.live;
}

/** Internal stages -> 3 friendly steps. Pure function: same log in, same steps out (easy to reason about). */
export function searchSteps(job: Job): Step[] {
  const log = job.log;
  const city = nice(job.target.split("/")[0] ?? "");
  const found = last(log, /(\d+) found -> (\d+) after dedupe/); // both sources answered, duplicates removed
  const checking = !!last(log, /^Checking (\d+) websites/);
  const checked = siteCheck(log);
  const saving = !!last(log, /^Estimating company sizes/); // the last stage: sizes, then the save
  const done = job.state === "done";
  const r = (job.result ?? {}) as { new?: number };

  // Each step runs from "its start line" until "the next step's start line".
  const at = (started: boolean, finished: boolean): Status => (done || finished ? "done" : started ? "running" : "pending");

  return [
    {
      label: `Looking for companies in ${city}`,
      status: at(true, !!found),
      detail: found ? `${found[2]} found` : undefined,
    },
    {
      label: "Checking their websites",
      status: at(checking, !!checked),
      detail: checked ? `${checked.live} are online` : undefined,
    },
    {
      label: "Saving them to your list",
      status: at(saving, false),
      detail: done && r.new !== undefined ? `${r.new} new` : undefined,
    },
  ];
}

/** 83 -> "1:23" */
export function clock(seconds: number) {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

const ICON: Record<Status, React.ReactNode> = {
  pending: <Circle size={16} className="text-rule" aria-hidden />,
  running: <LoaderCircle size={16} className="animate-spin text-verdigris" aria-hidden />,
  done: <CheckCircle2 size={16} className="text-verdigris" aria-hidden />,
};
const SAY: Record<Status, string> = { pending: "to do", running: "now", done: "done" };

export function SearchProgress({ job }: { job: Job }) {
  // A clock that re-renders once a second. The start time comes from the server (job.started), so a
  // reload mid-search shows the true time, not 0:00.
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(t);
  }, []);

  const steps = searchSteps(job);
  const current = steps.find((s) => s.status === "running");
  const queued = job.state === "queued";
  // The bar: each finished step fills a third, the running one half of its third. Honest enough: we don't
  // know how long a step will take, so it moves only when a step really changes (no fake creeping).
  const doneCount = steps.filter((s) => s.status === "done").length;
  const filled = queued ? 0 : (doneCount + (current ? 0.5 : 0)) / steps.length;

  return (
    <div className="mt-3 max-w-xl rounded-xl border border-rule bg-sheet p-4 shadow-card">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-sm font-semibold">{queued ? "Waiting for another task to finish…" : "Searching the web"}</p>
        {!queued && (
          <span className="font-mono text-sm tabular-nums text-pencil" aria-label="time so far">
            {clock(now - (job.started ?? job.created))}
          </span>
        )}
      </div>
      <div
        className="mt-3 h-1.5 overflow-hidden rounded-full bg-paper"
        role="progressbar"
        aria-label="Search progress"
        aria-valuemin={0}
        aria-valuemax={steps.length}
        aria-valuenow={doneCount}
      >
        <div className="h-full rounded-full bg-verdigris transition-[width] duration-700 ease-out" style={{ width: `${filled * 100}%` }} />
      </div>
      {/* Screen readers hear only the step that changes, not the whole list every second. */}
      <p className="sr-only" aria-live="polite">
        {current?.label}
      </p>
      <ol className="mt-3 space-y-2">
        {steps.map((s) => (
          <li key={s.label} className="flex items-start gap-2.5 text-sm">
            <span className="mt-0.5 shrink-0">{ICON[s.status]}</span>
            <span className={s.status === "pending" ? "text-pencil" : s.status === "running" ? "font-semibold" : ""}>
              {s.label}
              <span className="sr-only"> ({SAY[s.status]})</span>
              {s.detail && <span className="font-normal text-pencil"> · {s.detail}</span>}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-xs text-pencil">Usually 2 to 4 minutes. You can keep using the app meanwhile.</p>
    </div>
  );
}

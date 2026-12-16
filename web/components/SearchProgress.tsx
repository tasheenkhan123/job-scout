"use client";

import { CheckCircle2, Circle, CircleAlert, CircleMinus, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { type Job } from "@/lib/api";

/**
 * A web search, shown as a checklist that ticks itself off, plus a running clock.
 * Why not a spinner: a search takes minutes, and a spinner looks the same at second 5 and at minute 5,
 * so you can't tell "working" from "stuck". Named steps + a clock show it is moving.
 *
 * The steps are read from the job's log: the lines job_scout/companies/finder.py prints at each stage.
 * (tests/test_search_log.py pins those lines, so rewording one there fails a test instead of silently
 * freezing a step here.)
 */

type Status = "pending" | "running" | "done" | "skipped" | "failed";
type Step = { label: string; status: Status; detail?: string };

/** The last log line matching `re`, as its match (so we can read the numbers in it). */
function last(log: string[], re: RegExp) {
  for (let k = log.length - 1; k >= 0; k--) {
    const m = log[k].trim().match(re);
    if (m) return m;
  }
  return null;
}

/** Turn the log into the 6 steps. Pure function: same log in, same steps out (easy to reason about). */
export function searchSteps(job: Job): Step[] {
  const log = job.log;
  const ended = job.state === "done" || job.state === "error";
  const status = (started: boolean, done: boolean, skipped = false): Status =>
    skipped ? "skipped" : done || job.state === "done" ? "done" : !started ? "pending" : job.state === "error" ? "failed" : "running";

  // The two sources run at the same time, so both can be "running" together.
  const source = (key: string, label: string, unit: string, busy: string): Step => {
    const started = !!last(log, new RegExp(`^Asking ${key}\\.\\.\\.`));
    const got = last(log, new RegExp(`\\[${key}\\] (\\d+) compan`));
    const skipped = !!last(log, new RegExp(`\\[${key}\\] skipped`));
    const retrying = !!last(log, new RegExp(`\\[${key}\\] .*retrying`));
    const cached = !!last(log, new RegExp(`\\[${key}\\] using cached`));
    return {
      label,
      status: status(started, !!got, skipped),
      detail: got ? `${got[1]} ${unit}` : skipped ? "servers busy, skipped" : cached ? "using saved map data" : retrying ? busy : undefined,
    };
  };

  const dedupe = last(log, /(\d+) found -> (\d+) after dedupe/);
  const checking = last(log, /^Checking (\d+) websites/);
  const live = last(log, /^-> (\d+) load \((\d+) dead/);
  const sizing = !!last(log, /^Estimating company sizes/);
  const sized = last(log, /^-> (\d+) small\/mid\/unknown, (\d+) large/);
  const r = (job.result ?? {}) as { new?: number };

  return [
    source("osm", "Looking up offices on OpenStreetMap", "with a website", "map server busy, trying another…"),
    source("llm", "Asking the AI for company ideas", "ideas", "asking again…"),
    {
      label: "Removing duplicates",
      status: status(!!dedupe, !!dedupe),
      detail: dedupe ? `${dedupe[1]} → ${dedupe[2]} unique` : undefined,
    },
    {
      label: "Checking each website loads",
      status: status(!!checking, !!live),
      detail: live ? `${live[1]} load, ${live[2]} dead` : checking ? `${checking[1]} sites` : undefined,
    },
    {
      label: "Estimating company sizes",
      status: status(sizing, !!sized),
      detail: sized ? `${sized[1]} small or mid, ${sized[2]} large` : undefined,
    },
    {
      label: "Saving to your list",
      status: ended && job.state === "done" ? "done" : status(!!sized, false),
      detail: job.state === "done" && r.new !== undefined ? `${r.new} new` : undefined,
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
  skipped: <CircleMinus size={16} className="text-pencil" aria-hidden />,
  failed: <CircleAlert size={16} className="text-amber" aria-hidden />,
};
const SAY: Record<Status, string> = { pending: "to do", running: "now", done: "done", skipped: "skipped", failed: "stopped" };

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

  return (
    <div className="mt-3 max-w-xl rounded-xl border border-rule bg-sheet p-4 shadow-card">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-sm font-semibold">{queued ? "Waiting for the job before it to finish…" : "Searching the web for companies"}</p>
        {!queued && (
          <span className="font-mono text-sm tabular-nums text-pencil" aria-label="time so far">
            {clock(now - (job.started ?? job.created))}
          </span>
        )}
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
      <p className="mt-3 text-xs text-pencil">You can keep using the app. This keeps going in the background.</p>
    </div>
  );
}

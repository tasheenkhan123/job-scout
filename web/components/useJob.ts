"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { type Job, send } from "@/lib/api";
import { DEMO } from "@/lib/demo";

const POLL_MS = 1000;
const active = (j: Job | null) => j?.state === "queued" || j?.state === "running";

/**
 * Run a long pipeline step as a background job and follow it.
 *   start("/api/companies/x.com/research") -> POST answers at once with a job (202)
 *   then GET /api/jobs/{id} every second until it is done or failed; the log grows as it runs.
 * Polling is the simplest way to follow a job: one tiny request a second, works through any proxy.
 * The push alternatives (Server-Sent Events, WebSockets) cost an always-open connection and more code.
 *
 * On mount it also looks for a job of this kind that is still running (she reloaded the page mid-job),
 * so the page picks it up instead of showing an idle button.
 */
export function useJob(kind: Job["kind"], target: string, onDone: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone; // always call the latest callback without restarting the polling

  useEffect(() => {
    if (DEMO) return; // no backend in the public demo, so no jobs to pick up
    let cancelled = false;
    fetch("/api/jobs")
      .then((r) => (r.ok ? r.json() : []))
      .then((jobs: Job[]) => {
        const running = jobs.find((j) => j.kind === kind && j.target === target && active(j));
        if (running && !cancelled) setJob(running);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [kind, target]);

  useEffect(() => {
    if (!job || !active(job)) return;
    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/jobs/${job.id}`);
        if (!res.ok) throw new Error("The API restarted and forgot this job. Start it again.");
        const next: Job = await res.json();
        setJob(next);
        if (next.state === "done") onDoneRef.current(next);
      } catch (e) {
        setJob({ ...job, state: "error", error: (e as Error).message });
      }
    }, POLL_MS);
    return () => clearTimeout(timer); // leaving the page stops the polling (the job itself keeps running)
  }, [job]);

  const start = useCallback(async (path: string, body?: unknown) => {
    if (DEMO) return; // a second lock behind the disabled buttons: the demo never starts a paid job
    setStartError(null);
    try {
      setJob(await send<Job>("POST", path, body));
    } catch (e) {
      setStartError((e as Error).message);
    }
  }, []);

  return { job, start, running: active(job), startError };
}

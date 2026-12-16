"use client";

import { FileSearch } from "lucide-react";
import { useRouter } from "next/navigation";
import { JobStatus } from "./JobStatus";
import { useJob } from "./useJob";

/** Starts research for one company; when the job finishes, router.refresh() re-runs the server
 *  component above it, so the new facts appear without a full page reload. */
export function ResearchButton({ domain, again, primary }: { domain: string; again: boolean; primary: boolean }) {
  const router = useRouter();
  const research = useJob("research", domain, () => router.refresh());
  return (
    <div className="w-full">
      <button
        className={primary ? "btn-primary" : "btn-quiet"}
        disabled={research.running}
        onClick={() => research.start(`/api/companies/${encodeURIComponent(domain)}/research`)}
      >
        <FileSearch size={16} aria-hidden />
        {research.running ? "Researching…" : again ? "Research again" : "Research this company"}
      </button>
      <p className="mt-2 text-xs text-pencil">
        Reads up to 7 of their pages (1 s apart, robots.txt respected), then 1 LLM call of about 4k tokens. 15 to 60 s.
      </p>
      <JobStatus job={research.job} startError={research.startError} />
    </div>
  );
}

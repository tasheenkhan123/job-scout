"use client";

import {
  BadgeCheck,
  BookOpen,
  Building2,
  Check as CheckIcon,
  Copy,
  ExternalLink,
  Globe,
  ListChecks,
  Package,
  PenLine,
  RefreshCw,
  Save,
  ShieldCheck,
  Undo2,
  X,
} from "lucide-react";
import { useState } from "react";
import { type Check, type Fact, type Review, domainOf, send } from "@/lib/api";
import { JobStatus } from "./JobStatus";
import { Postmark } from "./Postmark";
import { Avatar, Pill, Trail, companiesHref } from "./ui";
import { useJob } from "./useJob";

const STALE = "(stale: text edited, re-check with the judge) ";

/**
 * The review screen's interactive part. `review` is the server's latest answer; `subject`/`body` are
 * what she is typing. "edited" = the two differ, and it drives the same rules as the Streamlit page:
 * Approve and Re-check need saved text; saving re-runs the free code checks and marks the LLM's stale.
 */
export function DraftDesk({ initial }: { initial: Review }) {
  const [review, setReview] = useState(initial);
  const draft = review.draft;
  const [subject, setSubject] = useState(draft?.subject ?? "");
  const [body, setBody] = useState(draft?.body ?? "");
  const [mode, setMode] = useState<"write" | "preview">("write");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [justApproved, setJustApproved] = useState(false);
  const [copied, setCopied] = useState(false);

  const domain = review.company.domain;
  const base = `/api/drafts/${encodeURIComponent(domain)}`;

  function take(next: Review) {
    setReview(next);
    setSubject(next.draft?.subject ?? "");
    setBody(next.draft?.body ?? "");
  }
  async function reload() {
    const res = await fetch(base);
    if (res.ok) take(await res.json());
  }
  async function act(method: "PUT", path: string, payload: unknown, after?: (r: Review) => void) {
    setBusy(true);
    setError(null);
    try {
      const next = await send<Review>(method, path, payload);
      take(next);
      after?.(next);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const writeJob = useJob("draft", domain, reload);
  const recheckJob = useJob("recheck", domain, reload);
  const jobRunning = writeJob.running || recheckJob.running;

  const edited = !!draft && (subject !== draft.subject || body !== draft.body);
  const words = body.split(/\s+/).filter(Boolean).length;
  const [minW, maxW] = review.word_range;
  const approved = draft?.status === "approved";
  const to = review.emails.own[0];
  const fullText = `Subject: ${subject}\n\n${body.trimEnd()}\n\n${review.signature}`;

  function rewrite() {
    if ((edited || approved) && !confirm("Write a new draft? It replaces the current text" + (approved ? " and its approval." : " and your unsaved edits."))) return;
    writeJob.start(`${base}/generate`);
  }

  async function copy() {
    await navigator.clipboard.writeText(fullText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  const { city, industry } = review.company;

  return (
    <div className="pt-8">
      <Trail
        steps={[
          { label: "Search", href: `/?${new URLSearchParams({ city, industry })}` },
          { label: "Companies", href: companiesHref(city, industry) },
          { label: review.company.name, href: `/companies/${encodeURIComponent(domain)}` },
          { label: "Email" },
        ]}
      />
      <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-2">
        <Avatar name={review.company.name} />
        <h1 className="text-3xl font-bold tracking-tight">{review.company.name}</h1>
        <a href={review.company.website} target="_blank" rel="noreferrer" className="link inline-flex items-center gap-1 text-sm">
          <Globe size={14} aria-hidden />
          {domain}
        </a>
        <StatusChip review={review} />
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,7fr)_minmax(0,4fr)] lg:gap-10">
        {/* ---- The letter ---- */}
        <section aria-label="The email">
          {!draft ? (
            <div className="rounded-sm bg-sheet p-6 shadow-sheet sm:p-10">
              <h2 className="text-xl font-bold">No draft yet</h2>
              <button className="btn-primary mt-4" disabled={writeJob.running} onClick={rewrite}>
                <PenLine size={16} aria-hidden />
                {writeJob.running ? "Writing…" : "Write the draft"}
              </button>
              <JobStatus job={writeJob.job} startError={writeJob.startError} />
              <AboutCompany review={review} />
            </div>
          ) : (
            <>
              <div className="mb-3 flex items-center justify-between gap-3">
                <div role="tablist" className="inline-flex rounded-md border border-rule bg-sheet p-0.5 text-sm">
                  {(["write", "preview"] as const).map((m) => (
                    <button
                      key={m}
                      role="tab"
                      aria-selected={mode === m}
                      onClick={() => setMode(m)}
                      className={`rounded px-3 py-1 font-semibold ${mode === m ? "bg-ink text-white" : "text-pencil hover:text-ink"}`}
                    >
                      {m === "write" ? "Edit" : "Preview and copy"}
                    </button>
                  ))}
                </div>
                {edited && <span className="text-xs font-semibold text-amber">Unsaved changes</span>}
              </div>

              <div className="relative rounded-sm bg-sheet shadow-sheet">
                {approved && (
                  <div className="absolute -right-2 -top-6 sm:right-6 sm:-top-8">
                    <Postmark date={draft.updated_at} land={justApproved} />
                  </div>
                )}
                <div className={`border-b border-rule px-5 py-4 text-sm sm:px-10 ${approved ? "pr-24 sm:pr-40" : ""}`}>
                  <p>
                    <span className="text-pencil">To </span>
                    {to ? <span className="font-semibold">{to}</span> : <span className="text-amber">no address on their own domain; check their contact page</span>}
                  </p>
                  <label className="mt-2 flex items-baseline gap-2">
                    <span className="text-pencil">Subject</span>
                    {mode === "write" ? (
                      <input aria-label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} className="w-full border-b border-transparent bg-transparent font-semibold focus:border-verdigris focus:outline-none" />
                    ) : (
                      <span className="font-semibold">{subject}</span>
                    )}
                  </label>
                </div>
                <div className="px-5 py-6 font-letter text-lg leading-[1.75] sm:px-10 sm:py-8">
                  {mode === "write" ? (
                    <textarea
                      aria-label="Email body"
                      value={body}
                      onChange={(e) => setBody(e.target.value)}
                      rows={Math.max(12, body.split("\n").length + 3)}
                      className="min-h-[16rem] w-full resize-none bg-transparent [field-sizing:content] focus:outline-none"
                    />
                  ) : (
                    <p className="whitespace-pre-wrap">{body.trimEnd()}</p>
                  )}
                  <p className="mt-4 whitespace-pre-wrap text-pencil">{review.signature}</p>
                </div>
              </div>

              <p className={`mt-2 text-xs ${words < minW || words > maxW ? "text-amber" : "text-pencil"}`}>
                {words} words; the target is {minW} to {maxW}. The signature is added by code, not the LLM.
              </p>

              {mode === "preview" ? (
                <div className="mt-5 flex flex-wrap items-center gap-3">
                  <button className="btn-primary" onClick={copy}>
                    {copied ? <CheckIcon size={16} aria-hidden /> : <Copy size={16} aria-hidden />}
                    {copied ? "Copied" : "Copy the email"}
                  </button>
                  <span className="text-xs text-pencil">Subject, body and signature, ready to paste into your own email.</span>
                  <p className="flex w-full items-center gap-2 rounded-lg bg-sky-soft px-3 py-2 text-sm font-medium text-sky">
                    <ShieldCheck size={16} aria-hidden className="shrink-0" />
                    Job Scout never sends anything. You paste it into Gmail and press send yourself.
                  </p>
                </div>
              ) : (
                <div className="mt-5 flex flex-wrap items-start gap-3">
                  <button className="btn-quiet" disabled={!edited || busy} onClick={() => act("PUT", base, { subject, body })}>
                    <Save size={16} aria-hidden />
                    Save edit
                  </button>
                  <button className="btn-quiet" disabled={edited || jobRunning} onClick={() => recheckJob.start(`${base}/recheck`)} title={edited ? "Save first: the judge checks the saved text" : "1 LLM call"}>
                    <ListChecks size={16} aria-hidden />
                    {recheckJob.running ? "Checking…" : "Re-check"}
                  </button>
                  <button className="btn-quiet" disabled={jobRunning} onClick={rewrite} title="A new draft: 2 to 4 LLM calls">
                    <RefreshCw size={16} aria-hidden />
                    {writeJob.running ? "Rewriting…" : "Rewrite"}
                  </button>
                  <span className="flex-1" />
                  {approved ? (
                    <button className="btn-quiet" disabled={busy} onClick={() => act("PUT", `${base}/status`, { status: "draft" }, () => setJustApproved(false))}>
                      <Undo2 size={16} aria-hidden />
                      Unapprove
                    </button>
                  ) : (
                    <button className="btn-stamp" disabled={edited || busy || jobRunning} title={edited ? "Save your edits first" : undefined} onClick={() => act("PUT", `${base}/status`, { status: "approved" }, () => setJustApproved(true))}>
                      <BadgeCheck size={16} aria-hidden />
                      Approve
                    </button>
                  )}
                </div>
              )}
              {mode === "write" && (
                <p className="mt-2 text-xs text-pencil">
                  Re-check: 1 LLM call. Rewrite: 2 to 4 calls, 1 to 3 minutes. {approved ? "Saving an edit puts it back to draft." : edited ? "Approve needs your edits saved first." : ""}
                </p>
              )}
              {error && <p className="mt-3 rounded-md bg-amber-soft px-3 py-2 text-sm text-amber">{error}</p>}
              <JobStatus job={writeJob.job} startError={writeJob.startError} />
              <JobStatus job={recheckJob.job} startError={recheckJob.startError} />
            </>
          )}
        </section>

        {/* ---- What it is based on ---- */}
        <aside className="space-y-8">
          {draft && <Checks checks={draft.checks} edited={edited} />}
          <Facts review={review} />
          {draft && draft.chunks.length > 0 && (
            <details className="text-sm">
              <summary className="cursor-pointer font-semibold">Passages the writer was given ({draft.chunks.length})</summary>
              <p className="mt-2 text-xs text-pencil">The parts of their website closest in meaning to your CV strengths (the RAG step).</p>
              {draft.chunks.map((c, i) => (
                <blockquote key={i} className="mt-3 border-l-2 border-rule pl-3">
                  <p className="text-xs font-semibold text-pencil">Matched “{c.matched_strength}”, distance {c.distance}</p>
                  <p className="mt-1 line-clamp-6">{c.text}</p>
                  <a href={c.url} target="_blank" rel="noreferrer" className="link text-xs">
                    {c.url}
                  </a>
                </blockquote>
              ))}
            </details>
          )}
        </aside>
      </div>
    </div>
  );
}

/** A short "who are they" under "No draft yet", so you know who you're writing to before you press the button.
 *  The one-line description from the search reads cleaner than the site's own marketing line, so it goes first. */
function AboutCompany({ review }: { review: Review }) {
  const c = review.company;
  const p = review.profile;
  const summary = c.description || p.what_they_do?.value;
  const products = (p.products ?? []).slice(0, 2);
  if (!summary && !products.length) return null;
  return (
    <div className="mt-8 border-t border-rule pt-6">
      <h3 className="flex items-center gap-2 font-bold">
        <Building2 size={17} aria-hidden className="text-sky" />
        About {c.name}
      </h3>
      {summary && <p className="mt-2 max-w-prose">{summary}</p>}
      {products.length > 0 && (
        <ul className="mt-3 space-y-1.5 text-sm">
          {products.map((f) => (
            <li key={f.value} className="flex gap-2">
              <Package size={15} aria-hidden className="mt-0.5 shrink-0 text-pencil" />
              <span>{f.value}</span>
            </li>
          ))}
        </ul>
      )}
      <a href={c.website} target="_blank" rel="noreferrer" className="link mt-4 inline-flex items-center gap-1 text-sm">
        <Globe size={14} aria-hidden />
        Visit {domainOf(c.website)}
        <ExternalLink size={12} aria-hidden />
      </a>
    </div>
  );
}

function StatusChip({ review }: { review: Review }) {
  const d = review.draft;
  if (!d) return <Pill>No draft yet</Pill>;
  if (d.status === "approved") return <Pill tone="stamp" icon={BadgeCheck}>Approved</Pill>;
  return <Pill tone="verdigris" icon={PenLine}>Draft, needs your review</Pill>;
}

function Checks({ checks, edited }: { checks: Check[]; edited: boolean }) {
  if (!checks.length) return <p className="text-sm text-pencil">No checks saved for this text.</p>;
  const passed = checks.filter((c) => c.passed).length;
  return (
    <section aria-label="Checks">
      <h2 className="flex flex-wrap items-center gap-2 text-lg font-bold">
        <ListChecks size={18} aria-hidden className="text-verdigris" />
        Checks <span className={passed === checks.length ? "text-verdigris" : "text-amber"}>{passed} of {checks.length} passed</span>
      </h2>
      {edited && <p className="mt-1 text-xs text-amber">These are for the saved text. Save to re-run the code checks.</p>}
      {(
        [
          ["code", "Rules checked by code", "Free, exact, instant."],
          ["llm", "Judged by the LLM", "Opinions on tone and truth; 1 call."],
        ] as const
      ).map(([by, title, note]) => {
        const group = checks.filter((c) => c.by === by);
        if (!group.length) return null;
        return (
          <div key={by} className="mt-4">
            <h3 className="text-sm font-semibold">
              {title} <span className="font-normal text-pencil">{note}</span>
            </h3>
            <ul className="mt-2 space-y-2">
              {group.map((c) => {
                const stale = c.reason.startsWith(STALE);
                return (
                  <li key={c.name} className="flex gap-2 text-sm">
                    <span
                      aria-label={c.passed ? "passed" : "failed"}
                      className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full ${c.passed ? "bg-verdigris-soft text-verdigris" : "bg-amber-soft text-amber"}`}
                    >
                      {c.passed ? <CheckIcon size={12} strokeWidth={3} aria-hidden /> : <X size={12} strokeWidth={3} aria-hidden />}
                    </span>
                    <span>
                      <span className="font-semibold">{c.name.replaceAll("_", " ")}</span>
                      {stale && <span className="ml-2 rounded bg-amber-soft px-1.5 text-xs text-amber">stale</span>}
                      <span className="block text-pencil">{stale ? c.reason.slice(STALE.length) : c.reason}</span>
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </section>
  );
}

function Facts({ review }: { review: Review }) {
  const p = review.profile;
  const groups: [string, Fact[] | undefined][] = [
    ["Products and services", p.products],
    ["Clients", p.clients],
    ["Tech stack", p.tech_stack],
  ];
  return (
    <section aria-label="Company facts">
      <h2 className="flex items-center gap-2 text-lg font-bold">
        <BookOpen size={18} aria-hidden className="text-verdigris" />
        What the email may use
      </h2>
      <p className="mt-1 text-xs text-pencil">Every fact was quoted from their site and the quote checked by code. Each links to its page.</p>
      {review.emails.own.length > 0 && (
        <p className="mt-3 text-sm">
          <span className="text-pencil">Send to </span>
          <span className="font-semibold">{review.emails.own.join(", ")}</span>
        </p>
      )}
      {review.emails.other.length > 0 && (
        <p className="mt-2 rounded-md bg-amber-soft px-3 py-2 text-xs text-amber">
          On their page but not their domain (probably examples or clients): {review.emails.other.join(", ")}
        </p>
      )}
      {p.what_they_do && (
        <div className="mt-4">
          <h3 className="text-sm font-semibold text-pencil">What they do</h3>
          <p className="mt-1 text-sm">
            {p.what_they_do.value} <SourceLink url={p.what_they_do.source_url} />
          </p>
        </div>
      )}
      {groups.map(([title, facts]) =>
        facts?.length ? (
          <div key={title} className="mt-4">
            <h3 className="text-sm font-semibold text-pencil">{title}</h3>
            <ul className="mt-1 space-y-1 text-sm">
              {facts.map((f) => (
                <li key={f.value}>
                  {f.value} <SourceLink url={f.source_url} />
                </li>
              ))}
            </ul>
          </div>
        ) : null,
      )}
    </section>
  );
}

function SourceLink({ url }: { url: string }) {
  return (
    <a href={url} target="_blank" rel="noreferrer" className="link inline-flex items-center gap-0.5 text-xs" title={url}>
      source <ExternalLink size={11} aria-hidden />
    </a>
  );
}

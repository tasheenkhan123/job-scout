// The shapes job_scout/api.py returns, written once so the compiler catches a typo like `fit_score`.
// (At a bigger scale you would GENERATE these from FastAPI's OpenAPI schema at /openapi.json.)

export type Stage = "found" | "researched" | "unusable" | "drafted" | "approved";

export type CompanyRow = {
  domain: string;
  name: string;
  website: string;
  size: string;
  description: string;
  fit: number | null;
  matched: string;
  stage: Stage;
  facts: number;
  researched: boolean;
  // Only when skills were picked (?skills=python,react):
  skill_fit?: number | null; // embedding guess + a small bonus per skill a sourced tech-stack fact names
  skill_matched?: string; // the picked skill it sits closest to
  uses?: string[]; // skills a researched tech-stack fact names: a fact, not a guess
};

export type Skill = { slug: string; label: string; count?: number }; // count: saved companies that mention it

export type NextUp = { domain: string; name: string; city: string; industry: string; fit: number; stage: Stage };

export type CompanyList = {
  city: string;
  industry: string;
  companies: CompanyRow[];
  skills: Skill[];
  counts: { found: number; researched: number; drafted: number; approved: number };
};

export type SavedSearch = {
  city: string;
  industry: string;
  last_seen: string;
  found: number;
  researched: number;
  drafted: number;
  approved: number;
};

export type Fact ={ value: string; source_url: string; quote?: string; kind?: string };

export type Profile = {
  what_they_do?: Fact | null;
  products?: Fact[];
  clients?: Fact[];
  tech_stack?: Fact[];
  contacts?: Fact[];
};

export type Company = {
  domain: string;
  name: string;
  website: string;
  city: string;
  industry: string;
  size: string | null;
  description: string | null;
};

export type Dossier = {
  company: Company;
  fit: number | null;
  matched: string;
  stage: Stage;
  research: null | {
    site_ok: boolean;
    flags: string;
    facts_kept: number;
    facts_dropped: number;
    researched_at: string;
    profile: Profile | null;
  };
};

export type Check = { name: string; passed: boolean; reason: string; by: "code" | "llm" };
export type Chunk = { text: string; url: string; distance: number; matched_strength: string };

export type Review = {
  company: Company;
  profile: Profile;
  emails: { own: string[]; other: string[] };
  signature: string;
  word_range: [number, number];
  draft: null | {
    subject: string;
    body: string;
    status: "draft" | "approved";
    attempts: number;
    updated_at: string;
    checks: Check[];
    chunks: Chunk[];
  };
};

export type Job = {
  id: string;
  kind: "research" | "draft" | "recheck" | "search";
  target: string;
  state: "queued" | "running" | "done" | "error";
  log: string[];
  times: number[]; // seconds after start, one per log line (for timing stages; not shown)
  error: string | null;
  result: Record<string, unknown> | null;
  cost: { seconds: number; calls: number; tokens_in: number; tokens_out: number } | null;
  created: number; // unix seconds, when it was queued
  started: number | null; // unix seconds, when it began running (the search timer counts from here)
};

/** Server components call FastAPI directly (server to server); only the browser goes through the proxy. */
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function serverGet<T>(path: string): Promise<T> {
  // no-store: this data changes whenever a job finishes, so never serve a cached copy.
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!res.ok) throw new ApiError(res.status, await detail(res));
  return res.json();
}

/** Browser-side calls: a relative URL, so they go to this Next.js server and through the rewrite. */
export async function send<T>(method: "POST" | "PUT", path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new ApiError(res.status, await detail(res));
  return res.json();
}

async function detail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    return typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
  } catch {
    return `The API answered ${res.status}. Is it running? (python -m job_scout.api)`;
  }
}

/** "18 s, 1 LLM call, 4,035 tokens (2,749 in, 1,286 out)": the same cost line the Streamlit pages show. */
export function costLine(cost: Job["cost"]): string {
  if (!cost) return "";
  const n = (x: number) => x.toLocaleString("en-US");
  const calls = `${cost.calls} LLM call${cost.calls === 1 ? "" : "s"}`;
  const tokens = cost.tokens_in + cost.tokens_out;
  const tokenPart = tokens ? `, ${n(tokens)} tokens (${n(cost.tokens_in)} in, ${n(cost.tokens_out)} out)` : "";
  return `${Math.round(cost.seconds)} s, ${calls}${tokenPart}`;
}

export function domainOf(url: string): string {
  return url.replace(/^https?:\/\/(www\.)?/, "").split("/")[0];
}

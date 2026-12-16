// Server-side data loading. Only server components import this file, so the demo snapshot below is never
// sent to the browser (a client component importing it would ship all 146 KB in the page's JavaScript).
import demo from "@/demo-data/demo.json";
import { ApiError, detail } from "./api";
import { DEMO } from "./demo";

/** Server components call FastAPI directly (server to server); only the browser goes through the proxy. */
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export async function serverGet<T>(path: string): Promise<T> {
  if (DEMO) return fromSnapshot(path) as T;
  // no-store: this data changes whenever a job finishes, so never serve a cached copy.
  const res = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!res.ok) throw new ApiError(res.status, await detail(res));
  return res.json();
}

/** Answer a GET from the saved snapshot, the way the API would. Only the paths the pages actually ask for. */
function fromSnapshot(path: string): unknown {
  const url = new URL(path, "http://demo");
  const p = url.pathname;
  if (p === "/api/searches") return demo.searches;
  if (p === "/api/skills") return demo.skills;
  if (p === "/api/next-up") return demo.next_up;
  if (p === "/api/companies") {
    // Skills are ignored: ranking by skills needs the embedding model, which only runs in the local app.
    const city = (url.searchParams.get("city") ?? "bengaluru").trim().toLowerCase();
    const industry = (url.searchParams.get("industry") ?? "software").trim().toLowerCase();
    const lists = demo.lists as Record<string, unknown>;
    return (
      lists[`${city}|${industry}`] ?? {
        city, industry, companies: [], skills: [], counts: { found: 0, researched: 0, drafted: 0, approved: 0 },
      }
    );
  }
  const company = p.match(/^\/api\/companies\/([^/]+)$/);
  if (company) {
    const domain = decodeURIComponent(company[1]);
    const found = (demo.companies as Record<string, unknown>)[domain];
    if (!found) throw new ApiError(404, `No saved company with the domain ${domain}.`);
    return found;
  }
  throw new ApiError(404, "Not part of the read-only demo.");
}

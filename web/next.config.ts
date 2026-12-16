import type { NextConfig } from "next";

// Where FastAPI runs (job_scout/api.py). Only this Next.js server talks to it.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // PROXY, not CORS: the browser only ever calls its own origin (localhost:3000/api/...), and Next.js
  // forwards the request to FastAPI. Same origin = the browser's CORS rules never apply, and the API
  // never needs to be reachable from the browser directly.
  async rewrites() {
    // The public demo has no backend to forward to: it reads web/demo-data/demo.json instead (lib/server.ts).
    if (process.env.NEXT_PUBLIC_DEMO === "1") return [];
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;

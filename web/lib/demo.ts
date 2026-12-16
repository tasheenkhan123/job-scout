// The public demo (Vercel) has no Python backend: pages read a saved snapshot instead (web/demo-data/demo.json,
// made by scripts/export_demo.py) and every button that would call the LLM or change data is switched off.
//
// NEXT_PUBLIC_ on purpose: Next.js copies NEXT_PUBLIC_* values into the browser code at BUILD time, so client
// components (the buttons) can read it too. A plain DEMO=1 would only exist on the server. It's a flag, not a
// secret, so it's fine for the browser to see it. Changing it needs a rebuild (on Vercel: a redeploy).
export const DEMO = process.env.NEXT_PUBLIC_DEMO === "1";

export const DEMO_NOTE = "Needs the local app";

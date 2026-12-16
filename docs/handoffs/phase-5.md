# Handoff: Phase 5: Next.js frontend

**Date:** 2026-12-16
**Status:** done. Checked in the browser at 1440 px and 375 px on Searce: open → facts → edit + save → approve →
reload (approval kept) → preview. Searce then restored via the API (status draft, original text); its 7 LLM checks
now show "stale" until a Re-check (1 LLM call, not spent). 50 tests pass, `tsc` clean. Interview Q&A not run live
(questions in `docs/interview-qa.md`, Phase 5). Nothing committed.

## What was built
- `job_scout/api.py`: FastAPI app, only calls existing functions. Endpoints: companies list (ranked, counts),
  company dossier, draft review (GET), save edit (PUT: code checks re-run, LLM checks marked stale once, status → draft),
  status (PUT, `Literal["draft","approved"]`), jobs: research / generate / recheck / search (POST → 202 + job),
  `GET /api/jobs[/{id}]`. Jobs: in-memory dict, `ThreadPoolExecutor(max_workers=1)`, same kind+target while running
  returns the existing job, log via a stdout line-catcher, cost = seconds, calls, tokens in/out. Fit scores cached
  (key: profiles + companies + CV mtime). `python -m job_scout.api` binds 127.0.0.1:8000.
- `db.connect(check_same_thread=...)`: new optional flag (default unchanged) for FastAPI's threads.
- `tests/test_api.py`: 9 TestClient tests (temp DB, faked rank + drafter).
- `web/`: Next.js 16.3.3, React 19.2.8, Tailwind 3.4.17, TS 5.9.3 (same as Siftly, installed from the npm cache).
  `app/page.tsx` (server: search sentence, counts, list, dossier with track + next step), `app/drafts/[domain]/page.tsx`
  (server) + `components/DraftDesk.tsx` (client: edit / preview + copy, save, re-check, rewrite, approve, postmark),
  `components/useJob.ts` (POST then poll every 1 s; resumes a running job on reload), `JobStatus`, `Track`,
  `CompanyList`, `SearchSentence`, `ResearchButton`, `Postmark`, `lib/api.ts` (types, fetch helpers, cost line).
  `next.config.ts` rewrites `/api/*` → FastAPI. `next dev` generated `web/AGENTS.md` + `web/CLAUDE.md` (keep).
- README (system diagram, run both servers), LEARNING_NOTES + interview-qa Phase 5, requirements (fastapi, uvicorn).

## Decisions made (and why)
| Decision | Chosen | Why | Alternatives considered |
|---|---|---|---|
| Long steps | 202 + job id + polling | Drafts take 1-3 min; proxy timeouts, live log | Sync request; SSE/WebSockets; Celery/RQ |
| Workers | 1 | One 8k tokens/min budget; stdout capture is process-wide | Several workers |
| Browser → API | Next.js rewrite proxy | Same origin, no CORS | CORS on FastAPI |
| Rendering | Server components fetch, client only for state | Less JS, no loading flash, URL is the state | All client `useEffect` |
| Design | Letter desk: airmail grey, navy ink, verdigris actions, violet postmark; Schibsted Grotesk + Literata | Subject-specific, one bold element | Generic dashboard cards |
| Re-check | Keeps the approval | Same text; Streamlit resets it (default arg bug) | Mirror Streamlit |

## How to run it
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m job_scout.api
cd web; npm run dev          # http://localhost:3000   (first time: npm install --prefer-offline)
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m pytest
```
Node runs on Windows (WSL has no Node). First page load ~10 s (MiniLM loads for ranking).

## Known issues / shortcuts taken
- Jobs live in memory (restart forgets them); no login (127.0.0.1 only).
- Research / Rewrite / Re-check / Search jobs NOT run from the web UI (saves quota); covered by tests with fakes.
- Copy button not clicked in testing (would overwrite the clipboard). `next build` not run (dev + tsc only).
- Streamlit not re-opened in a browser; its only shared change is the backward-compatible `db.connect` flag.
- Streamlit's Re-check still un-approves and its stale note stacks (fixed in the API only).
- `.claude/launch.json` not created (side session can't write `.claude/`): add a "web" config if wanted.

## Notes for the next session
- Open items: review + approve the top-10 drafts (now in the web app); live mock interview (Phases 4 + 5).

## After Phase 5 (same day, her request): four-screen redesign
- She found one combined screen confusing and the UI "blank". Approved a sketch: one step per screen.
- `/` Search (sentence, "Try" chips, saved searches with progress tiles), `/companies` (tabs + filter, initials
  badges, stage pills, fit bars), `/companies/[domain]` (track, fact cards, next-step card, who to write to),
  `/drafts/[domain]` (trail, badge, icons). Shared pieces in `web/components/ui.tsx` (Avatar, Pill, StagePill,
  FitBar, Trail). Icons: `lucide-react` 1.34.0 (from the npm cache). New tints: sky, clay.
- API: `GET /api/searches` (saved city+industry pairs with counts, no ranking); the companies list now shows the
  researched "what they do" when there is one. 51 tests pass.
- Checked at 1280 px and 375 px (phone: next step moved above the facts, totals in 2 columns).
- Follow-up (her screenshot): "Try" chips replaced by two labelled dropdowns, Industry and City (native `<select>`,
  groups "Already searched" / "Not searched yet", plus "Other (type your own)…"). The headline sentence is now
  read-only. No step trail on `/` (it only said "Search"). Header: "Job Scout" centred and bigger. The "Nothing is
  ever sent" line left the header and is a blue note under "Copy the email" on the Email screen.
- Second round: no hint line under the search buttons; a finished search stays on `/` and says "N new companies"
  (it used to jump to the list, hiding the result). `JobStatus` shows no log or token counts, only a plain line.
  Size is a pill ("Medium company"), fit is "52% match with your CV" (`matchPercent` in `ui.tsx`, fit / 0.6).
  "No draft yet" card has an "About <company>" block (search description, 2 products, website link).
- Third round: `/` shows only the card for the picked industry + city (`components/SavedCard.tsx`, rendered by
  `SearchSentence`), or a dashed "not searched yet" card. The "Show companies" button is gone (the card opens it).
- Fourth round: **Skills multi-select** on `/` (`components/SkillsPicker.tsx`, hand-built disclosure + checkboxes;
  12 skills in `job_scout/skills.py`, served by `GET /api/skills`). Picks go in the URL (`&skills=python,react`) and
  through the card to `/companies`, which ranks by them: `GET /api/companies?skills=…` = mean MiniLM similarity
  (company text = description/what-they-do + products + tech stack, vectors cached like `fit_scores`, shared
  `_data_key`) + 0.05 per skill a researched tech-stack fact names ("Uses Python" tag, whole-word match). Unknown
  skill = 422. No skills = CV ranking as before. **Search page:** "Next up" card (`GET /api/next-up`, top 3 by CV fit,
  not approved/unusable, streamed in with Suspense) + "How it works" strip. `nice()` moved to `ui.tsx` (server-safe);
  avatar tints no longer use stamp violet. 54 tests pass. Checked at 1280 and 375 px. No LLM calls, no new searches.
- Fifth round (her voice notes): skills list now comes from the data: a 22-skill catalog in `skills.py`, but
  `/api/skills` returns only those the saved companies mention, with counts (19 today; Java, TypeScript, C/C++ have
  none). Industry ideas: software, edtech, fintech, AI. "Search the web" is a solid primary button, the 4th grid
  item (under Industry on wide screens, after the pickers on phones). Look: airmail stripe at the top (`.airmail`),
  paper grain on `html`, letterhead hairline under the logo. 56 tests pass. Checked at 1280 and 375 px.
- Sixth round (her voice note): airmail stripe removed (`.airmail` gone from layout + globals.css; grain and hairline kept).
  "How it works" rewritten to "you" (short, warm) as white cards with a faint big step number. Industry ideas:
  software, edtech, AI, fintech, SaaS, cybersecurity (`nice()` / new `inSentence()` spell SaaS and AI). Typing your own
  industry or city and pressing Enter starts the web search (same `runSearch` as the button; keydown, not per key).
  **Search progress:** `components/SearchProgress.tsx` turns the job log into 6 steps (pending/running/done/skipped)
  + an m:ss clock from the new `Job.started` (API). `tests/test_search_log.py` pins the finder log lines it reads.
  **Speed (measured on her real search):** OSM retries ~17 min then skipped; 2 LLM calls 58 s; 69 site checks 136 s.
  Changes: sources run at the same time (`finder._ask` in threads, config order kept for merge); OSM 3 tries × 90 s
  (was 6 × 180 s) then falls back to the older cached answer; `parallel_checks` 32 (114 sites: 182 s → 86 s).
  The 2 LLM calls stay one after the other (8k tokens/min free tier). `scripts/time_verify.py` re-times site checks.
  **Root cause found:** WSL networking on her laptop is flaky (no IPv6 route; IPv4 connects/DNS sometimes hang), while
  Windows reaches the same sites in 1–5 s. That search marked 32 of 69 live companies as dead (chargebee.com,
  moengage.com…). **Fixed (her go-ahead):** `%USERPROFILE%\.wslconfig` has
  `networkingMode=mirrored` (WSL uses Windows' network; undo = delete the line + `wsl --shutdown`). Re-timed 133
  saved sites: median 15.7 s -> 0.7 s, dead 26/114 -> 4/133, total 182 s -> 47 s. Re-running the software search
  should bring back the lost companies. 60 tests pass. Checked at 1280 and 375 px with a live search.
- Seventh round (her voice note: "too blank", sparkles look AI-made, numbered steps not wanted): the saved search card
  (`SavedCard.tsx`) is now the one dark navy card: serif title, a next-step line ("103 still to research"), the 4 counts
  on a route with stage icons (reached = filled tint, else hollow; violet only on Approved), faint postal wavy-line
  texture, white "Open the list" button. Next up: no Sparkles, serif heading + plain sentence outside the list, rows
  show an action verb by stage and a match ring (SVG) instead of a bare %. How it works: no numbers or boxes, icons on a
  dashed route (across at lg, down on phones), last step "Send it yourself" filled. Checked at 1280 and 375 px.
  Then her feedback: How it works restored to the round-6 cards (she didn't like the route); the saved card is light
  green (`bg-verdigris-soft`, verdigris button), not navy. Letterhead: compass mark in a verdigris circle + tagline
  "Find small companies. Learn what they do. Write to them yourself." Headline: serif (`font-letter`), the picked
  industry and city get a highlighter swipe (`Mark` in SearchSentence, new token `verdigris.mark` #C6E2DC).
  Then: logo is the "city tile" (her pick from 3 options: green square of street map + one pin, `CityTile` SVG in
  layout.tsx); headline back to plain grotesk bold, NO highlighted/coloured words (she dislikes highlighting).
  Tagline kept. Not yet browser-checked at 1280/375. Next: 5 background options (she finds the grey + grain "AI-looking").
- Eighth round: background is the "squared notebook" (her pick of 5): white `html` with 22 px pale-blue squares (new token `grid` #E6EDF4, two linear-gradients in globals.css); grain removed. `paper` grey kept for hover rows/chips. Wavy postmark lines (`Cancellation`) removed from `SavedCard`. Checked at 1280 and 375 px; tsc clean.
- Ninth round (search check): her last search had failed after 11.5 min (internet dropped; the size step didn't catch
  `APIConnectionError`, so nothing was saved). Fixes: size errors -> "unknown"; city-lookup errors -> OSM skipped;
  separate 10 s connect timeouts (`osm.CONNECT_TIMEOUT`, LLM `httpx.Timeout(60, connect=10)`, answer limit 120 -> 60 s).
  Measured: dead LLM attempt 120 s -> 10 s (`scripts/time_dead_network.py`); map step with overpass-api.de down
  385 s -> 58 s. One real search (before the timeout fix): 439 s, 10 new. Jobs now carry `times` (seconds per log
  line, debug only). Progress card = 3 plain steps + bar + clock (`searchSteps` in `SearchProgress.tsx` is the one
  mapping); search errors in plain words; "internet may be slow" hint when most sites don't answer. 61 tests pass.
- Tenth round (look): headline two-tone like the logo (city in verdigris, `SearchSentence.tsx`; reverses the old
  "no coloured words" rule). Mouse pointer = paper plane (her pick of 5): SVG data URL on `html` in globals.css,
  hotspot 3 3 (the tip), `auto` fallback; links/buttons/selects/checkboxes keep the hand, text boxes the I-beam.
  Buttons re-checked on a fresh load (React attached). Then: BOTH picked words green (industry + city). Page = her
  pick "C, cleaned up + notebook": notebook kept; one heading font on tool screens (SavedCard title, Next up, How it
  works all bold grotesk; serif Literata only on the letter); one card style (How it works = same full `rule` border
  as the Next up list; faint big step numbers removed). Checked at 1280 and 375 px; tsc clean.
  Not seen: the running card at 375 px (done line checked; a second search would spend LLM calls).
- Live demo (Vercel Hobby, account tasheenk18-6530, project `job-scout`, root dir `web`):
  https://job-scout-kappa-ruby.vercel.app. Read-only: `scripts/export_demo.py` (WSL python, TestClient, GETs only)
  writes `web/demo-data/demo.json` (no drafts, `matched` blanked, contacts dropped, refuses to write if any CV string
  appears). `NEXT_PUBLIC_DEMO=1` (Production + Preview) -> `lib/server.ts` reads the snapshot, rewrites off, Search /
  Research / skills disabled, draft page = "Drafts are private". Git-connected (Vercel GitHub app has access to
  job-scout + shiftly only), so every push to main redeploys. UPDATE the data = re-run the export, commit, push.
  Setting env values: use Bash, not PowerShell piping (it adds a BOM). `.vercelignore` allow-lists only `web/` (for
  manual `vercel deploy`). Checked live at 1280 and 375 px.
- Known rough edges: unresearched matches are guesses (said on the page); "Site not usable" companies still get a
  skill score (from the search's one-liner), unlike CV fit; the companies heading shows the city in lowercase.
- The Impeccable skill (pbakaus/impeccable) is installed globally at her request; NOT used yet. Note: its audit and
  critique reports may upload to impeccable.style unless opted out, it downloads an engine binary, and `hooks on`
  edits Claude settings. Tell her before the first run.

## Concepts learned this phase
- REST verbs + status codes (202/404/409/422); FastAPI + Depends; long-running jobs + polling; proxy vs CORS;
  server vs client components; URL as state; `router.refresh()`; design tokens. (full notes in LEARNING_NOTES.md)

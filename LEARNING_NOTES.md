# Learning Notes: Job Scout

My own interview notes. Updated every session.

## Project pitch (fill in by the end)
_What it does, who it's for, the tech stack, in 3–4 sentences._

## Key decisions
| Decision | What I chose | Why | Alternatives |
|---|---|---|---|
| Language | Python | Best scraping/AI libraries; Pydantic for typed schemas; what AI interviews expect | TypeScript (one language end to end, Zod instead of Pydantic) |
| LLM access | Plain SDK: the `openai` library against any **OpenAI-compatible** API | I see every request; I'll write the agent loop myself in Phase 2b; provider is a `.env` setting | LangChain (hides what happens), LangGraph (overkill now), LiteLLM (wraps 100+ providers, extra dependency), each provider's own SDK |
| LLM provider | Groq free tier (`openai/gpt-oss-120b`) now; Gemini paid key via AI Pro's $10/month Cloud credits as upgrade; Ollama locally for embeddings | Budget is zero. Groq: ~1,000 free requests/day, no billing setup. Gemini's free tier fell to ~20/day on Flash (Nov 2026), and AI Pro quota only applies inside the AI Studio website | Anthropic (paid only), OpenRouter (50/day free), Mistral (unclear terms) |
| Database | SQLite | One file, no server, built into Python; fits a single-user local tool | Postgres (multi-user, pgvector), but needs a server |
| Vector store | Chroma | Runs in-process, saves to a folder, metadata filters built in | pgvector (only with Postgres), FAISS (fast index, but no storage/metadata) |
| Interface | CLI now, Streamlit in Phase 3 | CLI is fastest to build; the review screen needs a UI. Core logic stays separate from both | CLI only, Streamlit only, a web framework |
| Dependencies | `venv` + `pip` + pinned `requirements.txt` | Built in, every step visible | `uv` (faster, lockfile), Poetry |
| LLM wrapper | All calls go through `job_scout/llm.py` | Rest of the code never imports the SDK, so swapping models or providers touches one file | Calling the SDK everywhere |
| Company sources (Phase 1) | OpenStreetMap (Overpass API) + LLM brainstorm, each behind an adapter | Both free. OSM = real but patchy (only ~40 Bengaluru IT offices have a website); LLM = broad but untrusted, so every site is verified | DuckDuckGo scraping (fragile, ToS grey), YC's hidden API (YC-only), Google Places / Clutch / LinkedIn (paid or forbidden) |
| Dedupe key | Normalised web domain (`www.Nilenso.com/about` → `nilenso.com`) | Every source has a website; names vary too much ("Nilenso" vs "Nilenso Software") | Fuzzy name matching (catches more, but false merges); eTLD+1 via `tldextract` (handles `.co.in` subdomains better) |
| Saving | SQLite, `domain` PRIMARY KEY + upsert (`INSERT ... ON CONFLICT DO UPDATE`) | Idempotent: re-runs update rows, never duplicate; `first_seen` kept | Check-then-insert in Python (race condition), `INSERT OR REPLACE` (deletes the row, loses `first_seen`) |
| Big-company filter | Blocklist in `sources.toml` + LLM *employee estimate*, cutoff applied in code (<200 small, <1000 mid) | Blocklist = predictable override; LLM covers names I didn't list; a number + my threshold beats the model's own "mid" label | Blocklist only (misses unknowns), LLM label only (no override, too generous) |
| Interface | `typing.Protocol` for `Source` | Any class with `name` + `find_companies` fits, no inheritance | Abstract base class (stricter, more ceremony) |
| Website checks | `requests` + `ThreadPoolExecutor` (16 at once) | I/O-bound: threads overlap the waiting; ~16x faster than one by one | `asyncio` + async client (scales further, more complex), multiprocessing (for CPU-bound work) |
| Overpass reliability | Retry with exponential backoff across 3 mirrors + 7-day disk cache | Free servers are often "at capacity"; office data changes slowly | Own Overpass server (overkill) |

## Concepts and terms
### Working with Claude
- **Context window:** everything the model can "see" at once: the chat, the files it has read, tool outputs. Bigger context means more cost, and answers get worse once it's very full.
- **Handoff doc:** a short file summarising what a session built and decided, so a fresh session can continue without the whole old conversation.
- **Compaction (`/compact`):** Claude summarises the current conversation to free up space. Handy, but it costs usage and can drop details.
- **Subagent:** a helper agent with its own separate context window, started by the main agent for one task; it reports back a summary.

### Phase 0: setup
- **Virtual environment (venv):** a private folder of packages for one project (`.venv/`), so projects don't fight over versions. Like a separate toolbox per project.
- **Pinned dependencies:** `requirements.txt` lists exact versions (`==`), so the same install works next month and on another machine.
- **Environment variables / `.env`:** settings and secrets live outside the code. `.env` holds real values and is gitignored; `.env.example` is committed to show which settings exist.
- **`python -m package.module`:** runs a module as part of its package, so imports like `from job_scout import config` work without path hacks.
- **Native extension:** a Python package that ships compiled machine code (a `.pyd` file on Windows) for speed, e.g. `pydantic_core`.
- **WSL2:** a real Linux system running in a lightweight VM inside Windows. Used here so Linux Python packages run without Windows blocking them, and to match Linux servers.
- **root / sudo:** `root` is Linux's admin user; `sudo` runs one command as admin and asks for your own password.
- **apt:** Ubuntu's package manager (like pip, but for the whole OS).
- **OpenAI-compatible API:** a request format many providers accept (Groq, Gemini, Ollama...), like USB-C for LLMs. One client library, many providers; trade-off: only features they all share.
- **Rate limit:** a provider's cap on requests per minute/day. Free tiers are mostly defined by these. Handle with retries + exponential backoff (Phase 2).
- **Lazy initialisation:** creating something (the API client) on first use instead of at import time, so missing settings fail with a clear message.
- **Code signing:** a digital signature proving who built a binary and that it wasn't changed. Python's own files are signed; most pip packages are not.

### Phase 1: company finder
- **API vs scraping:** an API hands you structured data on purpose (stable, allowed, limited to the menu); scraping picks data out of pages built for humans (anything visible, but breaks when the layout changes and is often against the terms).
- **Adapter pattern:** each source has its own format; a small adapter translates it into one shared shape (`Company`), like a travel plug adapter. Adding a source = adding one file; the pipeline doesn't change.
- **Normalisation:** turning different spellings of the same thing into one standard form before comparing (all URLs → bare lower-case domain).
- **Deduplication:** one record per real-world thing. Done with a dict keyed by domain: O(n), instead of comparing every pair (O(n²)). Duplicates are *merged* (keep the longer description, union of sources), not just dropped.
- **Idempotency:** doing it twice = doing it once (like pressing a lift button again). Here: unique key + upsert.
- **Upsert:** "update if it exists, else insert" in one SQL statement (`ON CONFLICT ... DO UPDATE`). `COALESCE(new, old)` keeps old data when the new source has none.
- **Geocoding:** turning a place name into map coordinates/IDs (Nominatim: "Bengaluru" → OSM relation 7902476).
- **Exponential backoff:** after a failure wait 5s, then 10s, 20s, 40s... so you don't hammer a struggling server. Plus: don't sleep after the *last* attempt.
- **Caching:** save an expensive answer and reuse it while it's fresh (7 days for OSM). Trade-off: data can be a week old.
- **Hallucination:** the LLM confidently names companies/websites that are wrong, dead, or mixed up (e.g. a company that shut down in 2023). Defence: never trust, verify (website must load). Limitation: a *live but wrong* site still passes.
- **JSON mode / structured output:** ask the provider to return valid JSON, then validate each item with Pydantic separately so one bad item doesn't sink the list (defensive parsing).
- **Concurrency for I/O:** threads overlap *waiting* (network). Python's GIL only blocks parallel *CPU* work, so threads are fine here.
- **Naming clash:** "domain" meant both business area and web domain, so the code calls the business one `industry`.

## Bugs and challenges solved
- **Phase 0: `ImportError: DLL load failed ... An Application Control policy has blocked this file`.**
  Symptom: importing `anthropic` crashed inside `pydantic_core`. Process: the traceback ended at a native `.pyd`, so this was the OS refusing to load a binary, not a Python bug. Checked the registry: Windows **Smart App Control** is on (enforcing). Compared signatures: Python's own `_ssl.pyd` is `Valid`, `_pydantic_core...pyd` is `NotSigned`. Cause: Smart App Control blocks unsigned native code without good reputation. Fix: run Python inside **WSL2** (Ubuntu), where SAC doesn't apply, instead of turning off a security feature. Code stays in the Windows folder; the venv lives in Linux at `~/.venvs/job-scout`.
- **Phase 0: `apt update` hung forever in Ubuntu.**
  Process: checked running processes (apt stuck downloading for 11+ min) → DNS worked → HTTP request timed out → tested from *Windows* too: `http://archive.ubuntu.com` timed out, but `https://archive.ubuntu.com` and `http://example.com` worked. So it was the network, not WSL: plain HTTP to Ubuntu's servers is blocked/broken on my connection. Fix: switched apt sources to `https://` in `/etc/apt/sources.list.d/ubuntu.sources` (backup at `/root/ubuntu.sources.bak-http`). Lesson: narrow it down by changing one variable at a time (DNS vs connection, IPv4 vs IPv6, HTTP vs HTTPS, WSL vs Windows).

- **Phase 1: companies re-judged "large" kept their old "mid" label forever (my STAR story).**
  Situation: the finder dropped large companies *before* saving. Task: a re-run should correct wrong size labels. Action: on the second run, Whatfix, MoEngage and Capillary were judged "large" and dropped, yet the database still showed them as "mid" from run 1, because a dropped company never reaches the save step, so its row is never updated. Also found: a new "unknown" overwrote a real estimate, because `COALESCE` only skips NULL. Fix: **store facts, filter when reading**: save every verified company with its latest size and hide "large" in the `list_companies` query; upsert uses `COALESCE(NULLIF(new,'unknown'), old, new)`. Result: tested in-memory (mid → unknown keeps mid; large hides it; row survives so a later run can correct it); clean re-run gave 117 rows, 117 distinct domains.
- **Phase 1: LLM said "unknown" size even for famous companies.** Process: printed the raw reply for 5 known companies → valid JSON, but `null` for CRED and Exotel, so parsing was fine and the *prompt* was the cause: "Do not guess wildly; null is fine" made the model abstain. Fix: ask for "a rough best estimate, null ONLY if never heard of it". Lesson: models follow cautionary wording very literally; debug by looking at the raw output before changing code.
- **Phase 1: Overpass (OpenStreetMap) kept failing.** 502 "at capacity" and timeouts on 3 servers. Process: sent a tiny one-node query to separate "query too heavy" from "server down" → main server answered after ~38s, so it was load, not our query. Fix: retry with exponential backoff across mirrors (succeeded on the 4th attempt) + 7-day disk cache. Also fixed my own bug: the loop slept 40s even after the last attempt.

## What I'd improve next
- Read each company's homepage to confirm it matches the name (catches wrong-company sites like Zeta → zetaglobal.com and hijacked domains) → Phase 2.
- Fuzzy name matching as a second dedupe check ("Fyle" on fyle.io and fylehq.com).
- LLM relevance check per industry (Ather Energy is EVs, not software).
- At scale: download regional OSM data once instead of querying a shared server; throttle LLM calls; skip websites verified recently.

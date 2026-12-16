# Learning Notes: Job Scout

My own interview notes. Updated every session.

## Project pitch
Job Scout is a Python tool I built for my own internship search. You pick a city and an industry; it finds small
and mid-sized companies (OpenStreetMap + an LLM, deduplicated by web domain, big firms filtered out), researches
each company's website into a profile where **every fact has a source quote that code checks**, and drafts a
personalised outreach email that an LLM judge checks and I review, edit and send myself. Stack: Groq's free
`gpt-oss-120b` through the `openai` SDK, Pydantic, SQLite, Chroma with local embeddings, pytest; the web app is
Next.js + TypeScript + Tailwind over a small FastAPI JSON API (Streamlit kept as a fallback UI).
Researching 50 companies + drafting 10 costs about $0.12-0.19 on a paid tier, or 2-3 days of the free tier.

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
| LLM rate limits (2a) | Own sliding-window throttle (30 req + 8,000 tokens/min) + own retry loop (exponential backoff + jitter, honours Retry-After); SDK retries off | I can explain every line; one place owns retries | `tenacity` library, SDK's built-in retries only, token bucket |
| HTML → text (2a) | `trafilatura`, falling back to BeautifulSoup `get_text()` when it returns < 300 chars | Drops menus/footers = fewer wasted tokens | BeautifulSoup only (noisy), html2text/Markdown (noisy) |
| Crawl scope (2a) | Homepage links on the same site matching keywords (path beats link text), ≤ 1 per type, ≤ 7 pages | Finds pages that really exist | Guessing paths (404s), sitemap.xml (missing or huge), LLM picks links (= Phase 2b agent) |
| Wrong-site check (2a) | Code: name on page + spam words (blocks the LLM call) **and** LLM verdict in the same extraction call; both must pass | Code is free and catches hijacked domains; only meaning catches same-name companies (Zeta) | Code only (misses Zeta), LLM only (pays for spam pages) |
| Grounding (2a) | Each fact = value + source_url + exact quote; code checks the quote is on that page (85% fuzzy tolerance), emails/phones checked exactly | Facts are verifiable; hallucinated ones are dropped automatically | Trust the LLM's source, LLM-as-judge (costs another call) |
| Embedding model (2a) | Chroma's default `all-MiniLM-L6-v2` (local ONNX) behind one `embedder()` function | Nothing to install or run; Ollama installer needs my sudo password | Ollama `nomic-embed-text` (better, a server to run), sentence-transformers (PyTorch), hosted API |
| Chroma setup (2a) | Embedded `PersistentClient` in `data/chroma/`, one collection, metadata per chunk, IDs `<url>#<n>` | No server; idempotent re-indexing | Client–server, in-memory, one collection per company |
| Tool-calling format (2b) | **Native** tool calling (`tools=` in the API, model returns `tool_calls`), loop written by hand | Model is trained for it; the standard meaning of "tool calling" | JSON in the prompt (any provider, parse it myself), LangChain/LangGraph agents (hide the loop) |
| Agent caps (2b) | 8 steps, 3,000 chars per page, stop if conversation > ~6,000 tokens, stop after 2 failed steps | Every step re-sends everything; one request must fit 8,000 tokens/min | 6 steps / 2,000 chars (cheaper, misses pages), 12 / 4,000 (requests too big) |
| Stop condition (2b) | `finish()` tool, OR a reply with no tool call, OR a cap; then 2a's extractor + `ground()` on the agent's pages | Only the page choice differs from 2a = fair test; one last request with all pages + a big reply wouldn't fit | Agent writes the profile itself in `finish(profile)` |
| Agent's knowledge base (2b) | Scratch Chroma collection `agent_pages`: only pages this run fetched | Fair (no free 2a data); lets it look inside long pages it only saw 3,000 chars of | Search all of Chroma (realistic memory, unfair test) |
| CV input (3) | LLM parses the CV once into `data/cv.json`; phone + email removed by code before the LLM sees it | Small prompts; strengths drive the search; the judge checks claims against it | Hand-written cv.yaml; raw CV in every prompt |
| Retrieval (3) | Checked profile facts + one Chroma search per strength, keep the 3 closest chunks | Embeddings are local, so extra searches are free; I know which strength matched | Profile only; 8 chunks |
| Quality check (3) | Code checks (countable rules) + LLM judge checklist (yes/no + reason), max 1 rewrite | Free + exact where possible; meaning needs an LLM; a checklist says exactly what to fix | Judge only flags; code only; "rate 1-10" |
| Fixed text (3) | Greeting + signature added by code | The model forgot the signature in test 1 ("model suggests, code decides") | Ask the model |
| Picking the top 10 (3) | Free fit ranking: embed every company's one-liner (or researched "what they do") + my strengths locally, score = similarity to my CLOSEST strength, then a human sieve | 0 LLM tokens for 117 companies; daily quota saved for research + drafts | LLM rates each company (costs tokens, biased); research everything first (~117 calls); pick by hand |
| Review screen (3) | Streamlit on 127.0.0.1, human approves, nothing is sent | A real page in a few lines of Python; localhost-only | CLI review |
| One-flow UI (4) | Streamlit multi-page app (`st.navigation`): new Find page + the Phase 3 review page reused; the UI only calls the existing functions | One place per step: the CLI and UI can't disagree | One giant page; a separate web framework (FastAPI + React: far more code) |
| UI logs (4) | Capture the pipeline's `print` output with `redirect_stdout` | No rewrite of working functions | Pass a `log` function into every step (cleaner, safe with many users) |
| Passing the company between pages (4) | URL query parameter `?domain=...` | Survives refresh, bookmarkable, one source of truth | `st.session_state` hand-over (lost the value in my test) |
| Crawler retries (4) | Retry once on timeout / connection drop / 429 / 5xx; never on 403, 404 or SSL errors; say WHY a page failed | Temporary failures often pass on a 2nd try; permanent ones never do, and hammering a site that blocks bots is rude | No retries (one blip loses a company); `tenacity`; retry everything |
| Daily quota (4) | Own `DailyLimit` error; a batch stops instead of marking the rest "failed" | The failure is the quota's, not the company's | Catch it like any other error (wrong data saved) |
| UI polish (4) | Stay in Streamlit; custom light theme in `.streamlit/config.toml`; master-detail Find page (click a row → company card with a Found → Researched → Drafted → Approved track); review page in tabs (Edit / Preview & copy / Checks) | The problem was the design, not the tool; a React + API rewrite = days for the same features | React/Next.js frontend + FastAPI (full control, much more code); custom CSS injection (fragile across Streamlit versions) |
| Tests (4) | pytest, offline: network blocked in `conftest.py`, LLM replies and HTTP answers faked with `monkeypatch` | Fast (2 s), free, same answer every run | Tests that call Groq (cost, flaky); `unittest` (more boilerplate) |
| Frontend (5) | Next.js 16 (App Router) + TypeScript + Tailwind 3 in `web/`, pinned to the versions already in my npm cache | Streamlit can't be designed freely; I already know Next.js; makes it a full-stack project | Keep Streamlit; React + Vite (no server rendering); plain HTML + htmx |
| API (5) | FastAPI in `job_scout/api.py`, only calls existing functions; bound to 127.0.0.1 | Typed request validation with Pydantic (already used), docs at `/docs` for free, tiny | Flask (no validation built in), Django (much bigger, own ORM) |
| Long steps (5) | Background jobs: `POST` returns `202` + job id, the page polls `GET /api/jobs/{id}` every second | A 3-minute request would hit proxy timeouts and show nothing until the end; polling shows the live log | Synchronous request (simple, times out); Server-Sent Events / WebSockets (push, more code); a real queue (Celery/RQ + Redis) |
| Job runner (5) | In-memory dict + `ThreadPoolExecutor(max_workers=1)`; same job twice = the running one is returned | One LLM budget (8k tokens/min) shared by all jobs; stdout capture is process-wide; double clicks don't spend quota twice | Several workers (would only fight over the rate limit); a jobs table (survives restarts) |
| Browser → API (5) | Next.js **rewrite** proxies `/api/*` to FastAPI (same origin) | No CORS config, API never exposed to the browser directly | CORS headers on FastAPI (two origins, an allow-list to maintain) |
| Rendering (5) | Server components fetch data (list, dossier, review); client components only for state/events (search sentence, filter, editor, job polling) | Less JavaScript shipped, no loading flash; data stays in the URL | Everything client-side with `useEffect` + fetch (loading flashes, more JS) |
| SQLite in the API (5) | One connection per request (FastAPI dependency with `yield`), `check_same_thread=False` | FastAPI may open and use the connection in different worker threads; still never shared between requests | One global connection (unsafe across threads); an ORM (SQLAlchemy) |
| Screen flow (5) | One step per screen (Search → Companies → Company → Email) with a trail on top, each its own URL | Calmer and easier to follow; each page fetches only what it shows | One master-detail page (faster to compare companies, but busy) |
| Design (5) | "Letter-writing desk": cool airmail grey, navy ink, verdigris for actions, violet only for the approval postmark; Schibsted Grotesk for the tool, Literata (a book serif) for the letter; the search bar is a sentence | Specific to the subject, not a generic dashboard; one bold element (the postmark), the rest quiet | KPI number cards + indigo accent (the generic dashboard look) |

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

### Phase 2a: company research (fixed pipeline)
- **Rate limits, measured:** Groq tells you your limits in response headers (`x-ratelimit-limit-tokens: 8000`, `...-requests: 1000`). Free tier for gpt-oss-120b = 1,000 requests/day and **8,000 tokens/minute**. Tokens/minute is the real bottleneck, not requests.
- **Throttling vs backoff:** throttling = *prevention* (pace yourself under the limit); backoff = *recovery* (after a 429, wait longer each time). Use both.
- **Sliding-window rate limiter:** remember (time, tokens) of every call in the last 60 s; before a new call, wait until it fits. Estimate the prompt first (~4 chars per token), then record the real count the provider reports. Alternative: token bucket (tokens refill at a steady rate).
- **Retryable vs not:** retry 429 / network errors / 5xx (about *timing*); never retry 400 / 401 / 413 (the same request fails the same way).
- **Jitter:** a little randomness added to the backoff wait, so clients that failed together don't retry together (the "thundering herd").
- **Retry-After header:** the server tells you how long to wait; trust it over your own guess. If it says hours, it's a daily limit: fail fast with a clear message.
- **Hidden retries:** the `openai` client retries twice by default. Stacked under our own loop, 1 attempt could become 3 requests. Set `max_retries=0` and own the logic in one place.
- **robots.txt:** a site's public "rules for bots" file (which paths not to crawl, sometimes a `Crawl-delay`). Not enforced by anything, it's etiquette and often a legal/ToS signal. Python's `urllib.robotparser` reads it.
- **Polite crawling:** one site at a time, a pause between requests to the same site, an honest User-Agent, and a size cap per page.
- **Boilerplate removal (trafilatura):** keeps a page's main content and drops menus, footers and cookie banners, saving tokens. Risk: it can drop useful bits (footer email, legal name), so we keep the full text separately for checks.
- **Mojibake / character encoding:** text decoded with the wrong encoding turns UTF-8 into junk like `ð¥`. Bytes are only text once you know the encoding.
- **Structured output + grounding:** the LLM fills a Pydantic schema where every fact has `source_url` + an exact `quote`; *our code* checks the quote is on that page and drops facts that fail. Grounding proves the words exist, not that the model *interpreted* them right (Zeta's "tech stack: NVIDIA Nemotron" came from a news headline).
- **Token budget:** cap the text per page and per company so prompt + reply fit the per-minute limit (about 18,000 chars ≈ 4,500 tokens).
- **Embedding:** text → a list of numbers where similar meanings are close together, like GPS coordinates for meaning. Changing the model means re-embedding everything (different "maps").
- **Chunking:** cut pages into ~800-character pieces with ~150 characters of **overlap**, so a search returns the relevant paragraph and a fact on a boundary isn't split. Chunk size is limited by what the embedding model can read (~256 tokens for MiniLM).
- **Contextual chunk header:** prefix each chunk with "Company X (careers page):" so a chunk saying "we use Kafka" still says *whose* Kafka.
- **Vector database (Chroma):** stores chunks + vectors + metadata, and finds the nearest vectors to a query (cosine distance). Metadata filters (`where={"domain": ...}`) limit a search to one company.
- **RAG (retrieval-augmented generation):** search the knowledge base for relevant chunks, then give them to the LLM to answer. Phase 3 will use this to write emails.
- **Pip dependency backtracking:** when the newest versions of packages don't fit together, pip tries older versions one by one, which can take many minutes. Pinning versions in `requirements.txt` avoids it next time.
- **Amdahl's law (revisited in 2b):** speeding up one part only helps by that part's share. 10 s crawl + 50 s LLM: 10× faster crawl → 51 s; 2× LLM → 35 s. Speed up the bottleneck.

### Phase 2b: company research (agent version)
- **Pipeline vs agent:** pipeline = a recipe, code decides every step (2a). Agent = a researcher, the LLM decides the next step in a loop (2b).
- **Tool calling:** we describe tools (name, description, JSON Schema of arguments); the model replies "call `fetch_page(url)`"; **our code** runs it and sends the result back. The model never runs anything itself.
- **Agent loop:** send conversation → model picks a tool → run it → append result → repeat until done or a cap. ~60 lines by hand, no framework.
- **The API is stateless:** it remembers nothing between calls, so every step re-sends the whole conversation. Tokens grow with every step: that's why agents cost ~3× more here.
- **Caps / guardrails:** step cap, token cap, error cap. Without them a confused agent loops forever (Hasura: 8 steps, mostly 404 guesses).
- **Stop condition:** an explicit `finish()` tool, plus "no tool call = done", plus the caps. Half the runs stopped by just replying.
- **Errors are results:** a tool that fails returns the error *as text* ("page did not load") so the model can try something else, instead of crashing.
- **Tool arguments are untrusted input:** the model wrote them, so check them (same-site only; it once typed `niloso.com`).
- **Tool hallucination:** the model called `repo_browser.open_file`, a tool that doesn't exist (from its training). Groq returned 400; we retry the step once.
- **Fair experiment:** change ONE thing (who picks pages), keep the rest identical (same extractor, grounding, token counter, empty rate-limit window before each run).
- **Noise vs signal:** one run per company and LLM output varies (Reckonsys: 7 / 15 / 11 facts), so ±3 facts is noise; 3× tokens on every site is signal.
- **Hybrid / escalation:** cheap pipeline first, agent only when the result is thin. Most companies cost 1 call.

### Phase 3: email drafter
- **Context assembly:** choosing exactly what the LLM sees for one task (here: checked facts + 3 passages + a short CV). Less, but relevant, beats everything.
- **RAG per strength:** search the company's pages once for each of my strengths; the closest passages are the "why you" link. The distance doubles as a free **fit score** (Nilenso 0.50 = good fit, Fenopix 0.79 = weak).
- **Prompt engineering:** give a fixed shape (hook, proof, ask), numbered sources (F1, C1) to cite, and rules a program could check ("90-150 words"), not vibes ("be concise").
- **LLM-as-judge:** a second LLM call grades the draft against a checklist. Yes/no + reason per rule is more consistent than a 1-10 score and tells the writer what to fix.
- **Calibrating a judge:** test the tester. My first judge passed a bad email 12/12; I re-ran it on that known-bad draft until it failed the right 5 checks.
- **Leniency / self-preference bias:** a model tends to approve text written in its own style. Same model as writer and judge = shared blind spots, so a human still reviews.
- **Hallucinated links:** "make the link explicit" pushed the writer to invent one ("I often need real-time charts"). Fix: only use CV wording, and say honestly when the link is weak.
- **Code checks vs LLM checks:** countable things (length, banned words, signature) in code: free, exact, instant. Meaning (is the hook specific? is it true?) needs the LLM. "The model suggests, the code decides."
- **Human in the loop:** the system only drafts; I approve every email and send it myself.
- **Data minimisation:** only send what's needed: my phone and email are removed before the CV goes to the LLM.
- **Streamlit:** a Python script becomes a web page. The whole script re-runs on every click; `st.session_state` keeps values between runs. SQLite connections can't cross threads, so I open one per run.
- **Fit ranking with embeddings:** put companies and my strengths on the same "map of meaning"; cosine similarity (1 = same direction) says how close. One matrix multiply scores every company against every strength. Use the MAX over strengths: one strong link is enough for an email.
- **A query that matches everything ranks nothing:** a generic target ("builds software") scored every agency ~0.5 and buried real fits. Useful queries must *discriminate*.
- **Binding to 127.0.0.1:** a server on 0.0.0.0 is reachable from other devices on the Wi-Fi; 127.0.0.1 = this laptop only.

### Phase 4: polish
- **Unit test:** a small automatic check of one piece of code ("given this input, expect that output"). 41 tests run in ~2 s.
- **Test doubles / monkeypatch:** replace a real dependency during a test (the LLM, `requests.get`) with a fake that returns a fixed answer. pytest's `monkeypatch` undoes it after each test.
- **Fixture:** setup code pytest runs for you (`conftest.py` blocks the network for EVERY test: `autouse=True`).
- **Offline tests:** tests must not touch the network: no cost, no flakiness, same result every run. Enforced, not promised.
- **A failing test has two suspects:** the test or the code. Of my 4 first failures, 3 were test bugs and 1 was a real bug.
- **Transient vs permanent errors:** retry what might work in a few seconds (timeout, 429, 503); never retry what won't (403 blocked, 404, broken certificate).
- **Retry-After header:** the server telling you how long to wait; it beats your own guess.
- **Fail soft per item, fail hard on shared limits:** one bad company is skipped and logged; a used-up daily quota stops the batch.
- **Multi-page Streamlit:** `st.navigation` + `st.Page`; `st.switch_page(..., query_params=...)` moves between pages and carries data in the URL.
- **Caching with a version key:** `@st.cache_data` keyed on "how many profiles + latest research time", so fit scores recompute only when research changes.
- **Cost accounting:** count input and output tokens separately: paid prices differ (output ~4× input), and gpt-oss's thinking counts as output.
- **Master-detail layout:** a list on one side, the selected item's details on the other (like an email inbox). One click instead of a separate picker.
- **Theming through config, not CSS:** colours, corners and borders set once in `.streamlit/config.toml`; every page follows. Custom CSS would break when Streamlit changes its HTML.
- **Cost vs throughput:** on the free tier the limit is tokens/minute and tokens/day, not dollars. Paying buys speed.

### Phase 5: Next.js frontend
- **REST:** URLs name *things* (`/api/drafts/searce.com`), HTTP verbs say what happens: `GET` reads, `PUT` replaces/saves, `POST` creates (here: starts a job). Status codes carry meaning: `202` accepted (work continues later), `404` no such thing, `409` conflict with current state (no research yet), `422` invalid request body.
- **FastAPI:** a Python web framework: decorate a function with a URL; request bodies are Pydantic models, so bad input is rejected with a 422 before my code runs. Free interactive docs at `/docs`.
- **Dependency injection (`Depends`):** an endpoint declares what it needs (`conn = Depends(get_conn)`) and FastAPI provides it; code after `yield` cleans up (closes the connection). Tests can swap it.
- **Uvicorn / ASGI:** the server process that runs the FastAPI app (FastAPI is the app, uvicorn is the waiter carrying requests to it).
- **Long-running jobs + polling:** don't hold a request open for minutes. Accept the work (`202` + id), run it in the background, let the client ask "done yet?" every second. Like a restaurant buzzer.
- **Idempotent job start:** the same job twice while one is running returns the running one (protects the quota from double clicks).
- **Proxy vs CORS:** browsers block a page from reading responses from *another origin* (scheme + host + port) unless that server sends CORS headers. A proxy (Next.js rewrite) makes the API look like the same origin, so the rule never applies.
- **Server vs client components:** server components run on the Next.js server, can fetch data directly and ship no JS; client components (`"use client"`) run in the browser and are needed for state, effects and click handlers. Rule: server for reading, client for interacting.
- **URL as state:** `?city=&industry=&open=` decides what the page shows, so refresh, back button and shared links all work.
- **`router.refresh()`:** re-runs the server components for the current URL and merges the new HTML, keeping client state. Used after a job finishes.
- **`loading.tsx` / `error.tsx`:** Next.js shows `loading` instantly while a server component waits (Suspense), and `error` when it throws (an error boundary).
- **Design tokens:** colours, fonts and the type scale named once in `tailwind.config.ts`, used everywhere by name.
- **`field-sizing: content`:** CSS that makes an input or textarea grow with its text (the search sentence, the letter body).
- **Accessible name:** what a screen reader announces for a control; a `<label>` wrapping an input can produce a wrong one, `aria-label` sets it directly.
- **Native `<select>` vs custom dropdown:** the Search screen uses real `<select>`s styled with CSS (`appearance-none` + a chevron icon). Native means keyboard, screen readers and the phone's own picker work for free. A custom dropdown (or a library like Radix/Headless UI) allows type-to-filter, but you must build the keyboard and ARIA handling yourself. "Other (type your own)…" swaps the select for a text box, so new cities still work. `<optgroup>` splits options into "Already searched" (instant, free) and "Not searched yet".
- **Show results, hide process:** job logs and token counts are for the developer (still in `GET /api/jobs` and the API console), not the user. The page shows one plain line ("Reading their website… usually under a minute") and the outcome ("Search finished: 3 new companies"). A search that jumped straight to the list hid that outcome, so a run that found nothing new looked broken.
- **Fit as a match %:** the raw fit is a cosine similarity (~0.1 to 0.55). Shown as % of the best score we see (0.6): 0.48 -> 80%. Honest caveat: it ranks companies against each other; it isn't a probability.
- **One source of truth for input:** the headline sentence used to be editable *and* the chips changed it: two ways to do one thing. Now the dropdowns are the only input and the sentence just reads them out.
- **Accessible multi-select (Skills picker, built by hand):** a *disclosure* button (`aria-expanded`, `aria-controls`) opens a panel of **real checkboxes** in a `<fieldset>`. Real checkboxes give Space-to-toggle, Tab order and "checked" announcements for free. By hand: close on Escape *and give focus back to the button* (or a keyboard user is lost), close on a click outside (`pointerdown` on `document`). Picked skills are tags with their own "Remove Python" buttons, placed *beside* the toggle, because a button inside a button is invalid HTML. Alternatives: a library (Radix, Headless UI, react-select) adds type-to-filter but is a new dependency; a `<select multiple>` is native but needs Ctrl+click, which nobody knows.
- **Keyword tag vs embedding ranking (hybrid):** the *ranking* is an embedding guess: the skill's sentence and the company's text on the same "map of meaning", averaged over the picked skills, so "builds data pipelines" ranks for Python without the word. Works for every company, but it's fuzzy. The "Uses Python" *tag* is an exact whole-word match on a researched tech-stack fact: strict, researched companies only, but a sourced fact. A guess is never shown as a fact. The two are mixed: +0.05 to the score per skill a fact names. That's *hybrid search*, like search engines combining keywords (BM25) with vectors. Interview line: "embeddings for recall, keywords for precision."
- **Mean vs max over queries:** CV fit takes the *max* (one strong link is enough for an email); skills take the *mean* (she asked for all of them, so Python + React beats Python alone).
- **Streaming with `<Suspense>`:** "Next up" is an async server component in a Suspense boundary. The page is sent at once; the card streams in when the ~10 s first ranking is done. Its fallback has the same frame, so nothing jumps.
- **`"use client"` boundary:** a server component can't *call* a function exported from a `"use client"` file (it only gets a reference). Shared helpers like `nice()` live in a directive-free module (`ui.tsx`).
- **Curated catalog, filtered by data:** the skills list is a fixed catalog (each skill needs a clean sentence to embed and safe names to match), but `/api/skills` only offers the ones the saved companies mention, with a count, so no option leads to an empty list. Raw facts alone ("LLaMB", "NVIDIA RTX") would be noisy. Short names ("Go", "C", "Swift") count only in a tech-stack fact, never in a sentence ("go to market").
- **Design that doesn't look generated:** one motif that belongs to *this* app (the airmail-envelope stripe, in muted clay and sky tokens), a ~3% paper grain instead of a flat fill, and a hairline letterhead rule. Avoided: gradients everywhere, glass blur, emoji. One strong primary action per screen ("Search the web", solid verdigris, under Industry).
- **`history.replaceState` for URL state:** picks are written to the URL without a server round trip or a new Back-button entry; Next.js keeps its router in sync.

## Bugs and challenges solved
- **Phase 0: `ImportError: DLL load failed ... An Application Control policy has blocked this file`.**
  Symptom: importing `anthropic` crashed inside `pydantic_core`. Process: the traceback ended at a native `.pyd`, so this was the OS refusing to load a binary, not a Python bug. Checked the registry: Windows **Smart App Control** is on (enforcing). Compared signatures: Python's own `_ssl.pyd` is `Valid`, `_pydantic_core...pyd` is `NotSigned`. Cause: Smart App Control blocks unsigned native code without good reputation. Fix: run Python inside **WSL2** (Ubuntu), where SAC doesn't apply, instead of turning off a security feature. Code stays in the Windows folder; the venv lives in Linux at `~/.venvs/job-scout`.
- **Phase 0: `apt update` hung forever in Ubuntu.**
  Process: checked running processes (apt stuck downloading for 11+ min) → DNS worked → HTTP request timed out → tested from *Windows* too: `http://archive.ubuntu.com` timed out, but `https://archive.ubuntu.com` and `http://example.com` worked. So it was the network, not WSL: plain HTTP to Ubuntu's servers is blocked/broken on my connection. Fix: switched apt sources to `https://` in `/etc/apt/sources.list.d/ubuntu.sources` (backup at `/root/ubuntu.sources.bak-http`). Lesson: narrow it down by changing one variable at a time (DNS vs connection, IPv4 vs IPv6, HTTP vs HTTPS, WSL vs Windows).

- **Phase 1: companies re-judged "large" kept their old "mid" label forever (my STAR story).**
  Situation: the finder dropped large companies *before* saving. Task: a re-run should correct wrong size labels. Action: on the second run, Whatfix, MoEngage and Capillary were judged "large" and dropped, yet the database still showed them as "mid" from run 1, because a dropped company never reaches the save step, so its row is never updated. Also found: a new "unknown" overwrote a real estimate, because `COALESCE` only skips NULL. Fix: **store facts, filter when reading**: save every verified company with its latest size and hide "large" in the `list_companies` query; upsert uses `COALESCE(NULLIF(new,'unknown'), old, new)`. Result: tested in-memory (mid → unknown keeps mid; large hides it; row survives so a later run can correct it); clean re-run gave 117 rows, 117 distinct domains.
- **Phase 1: LLM said "unknown" size even for famous companies.** Process: printed the raw reply for 5 known companies → valid JSON, but `null` for CRED and Exotel, so parsing was fine and the *prompt* was the cause: "Do not guess wildly; null is fine" made the model abstain. Fix: ask for "a rough best estimate, null ONLY if never heard of it". Lesson: models follow cautionary wording very literally; debug by looking at the raw output before changing code.
- **Phase 1: Overpass (OpenStreetMap) kept failing.** 502 "at capacity" and timeouts on 3 servers. Process: sent a tiny one-node query to separate "query too heavy" from "server down" → main server answered after ~38s, so it was load, not our query. Fix: retry with exponential backoff across mirrors (succeeded on the 4th attempt) + 7-day disk cache. Also fixed my own bug: the loop slept 40s even after the last attempt.

- **Phase 2a: my fact checker threw away TRUE facts (my STAR story).**
  Short version: "My fact-checker was too strict and threw away true facts, so I made it handle small copying differences, then tested that it still caught fake ones."
  Situation: the LLM gives each fact an exact quote; my code checks the quote is on the page. Task: on a test batch it dropped 5 of 13 facts for Exotel. Action: compared each dropped quote with the page. Most were true: the model skipped words with "...", used a non-breaking hyphen (looks like "-", different character), or wrapped a real email in a made-up sentence. Fix: split quotes at "..." and check every piece, normalise look-alike characters, check emails/phones by value. Then tests that MUST still fail (invented quote, invented email, "..." with one fake piece). Result: Exotel 5 → 0 dropped (found Swiggy, Uber), Codemancers 4 → 0; the fakes were still caught. Lesson: a checker can fail in two directions.
- **Phase 2a: garbled text `ð¥` (mojibake).** The server didn't say its encoding, so `requests` assumed Latin-1 and UTF-8 emoji turned into junk. Fix: try UTF-8 first when no charset is given.
- **Phase 2a: products read from the Terms of Service.** The keyword "service" matched `terms-of-service`. Fix: skip legal/login paths; path beats link text; ignore long link texts.
- **Phase 2a: "exit code 255" that wasn't a failure.** I cut the output with `Select-Object -First 6`, which kills the program mid-print. Re-ran alone: exit 0, no errors. Lesson: an exit code says *that* it ended badly, not *why*; change one thing at a time.
- **Phase 2a: pip took 40+ minutes on chromadb.** Resolver backtracking + ~140 KB/s connection. Killed it, reran with visible output, measured the speed. Lesson: pin versions; heavy libraries pull dozens of dependencies.

- **Phase 2b: the agent "skipped" the homepage and rejected a real company.** Reckonsys: the agent called `list_links` on the homepage but never `fetch_page`, so the homepage text (with the company name) never reached the extractor, which then said "site doesn't match". Lesson: a pipeline guarantees steps an agent may skip; put must-have steps in code (give the agent the homepage up front).
- **Phase 2b: 2a crashed with `400 Failed to generate JSON`.** A "bad request" error, but caused by the model's random output breaking JSON mode, not by our request. `research_one` only caught ValueError/RuntimeError. Fix: also catch `openai.BadRequestError` and record it as a failure. Found only because the experiment ran many calls.

- **Phase 3: my LLM judge passed a bad email 12/12 (STAR story).** Situation: first test draft had no sign-off, one paragraph, two asks and a generic hook, yet every check passed. Task: make the quality check catch real problems. Action: diagnosed leniency (same model judging its own style, vague rules); made rules concrete with FAIL examples, added checks (one ask, specific subject, 3 paragraphs in code), moved the signature into code; then **re-judged the same bad draft**: it failed exactly the 5 right checks. Result: the next drafts got rejected for invented claims and fixed in the rewrite. Lesson: test your tester with a known-bad example.
- **Phase 3: the writer invented facts to make the email stronger.** "I often need real-time sales charts" (not in my CV). Cause: the prompt demanded an explicit link even when none existed. Fix: project details only from CV lines; an honest weak link is allowed; the judge checks claims about me in every paragraph.
- **Phase 3: my ranking put generic agencies on top.** First run: 7 of the top 8 matched the same generic "software products" target, not my strengths. Process: looked at the `matched` column, saw one query winning everything. Fix: dropped that target; AI companies and the ones I'd already researched moved up. Embeddings also can't tell a dead company or a sold domain (atom.com, ZestMoney): a human sieve is still needed.
- **Phase 3: "grounded" contact emails that weren't theirs.** SigTuple's profile listed `ananya@hospital.com`: example addresses printed on their contact page. Grounding passed them (the text IS on the page). Lesson: grounding proves *where* a fact came from, not *what it means*. Fix: the review screen flags emails not on the company's own domain. Also seen: DhiWise's site now shows a product called "Rocket" (the site check rightly refused it) and RazorThink's site is JavaScript-only (20 characters of text: our crawler doesn't run a browser).
- **Phase 3: one bad JSON reply threw away a good draft.** Groq 400 "Failed to validate JSON" on the rewrite crashed the company. Fix: retry each call once; if the rewrite still fails, keep the earlier draft.

- **Phase 4: a unit test found a real bug in my fact checker (STAR story).** Situation: I wrote tests for the grounding check, including "a dropped comma is forgiven", because the code comment said so. Task: make the tests pass honestly. Action: 4 tests failed; I checked each one asking "is the test wrong or the code?". Three were test bugs (a fake HTTP response with no stream to close; a phone number with different digits). One was real: the 85% rule needs ONE continuous matching run, so a comma in the *middle* split the quote into two ~50% halves and a true fact was thrown away. Fix: if the quote doesn't match, compare again with punctuation removed from both sides. Result: 41/41 pass, and tests prove invented words ("Uber" for "Swiggy") are still rejected. Lesson: a comment says what the code *should* do; only a test shows what it *does*.
- **Phase 4: the review page opened the wrong company.** Clicking "Write the draft" for Searce opened Codemancers (first in the list). Process: checked the data first (Searce WAS in the draftable list), so the bug was the hand-over between pages, not the database. Fix: put the company in the URL (`?domain=searce.com`) instead of session state. Also better: survives refresh and can be bookmarked.
- **Phase 4: a first click "did nothing".** In browser testing the page had scrolled between my screenshot and the click, so it hit empty space. Lesson: click elements by reference, not by pixel position.

- **Phase 5: re-checking an approved draft silently un-approved it (STAR story).** Situation: while turning the Streamlit review page into API endpoints, I copied each action's rules. Task: keep the same behaviour in the API. Action: Re-check calls `db.save_draft(...)` to store the new verdicts, and `save_draft` has `status="draft"` as its default, so re-judging the *same, unchanged* text reset an approved draft to draft. Also: saving an edit twice stacked "(stale: …) (stale: …)" on the LLM checks. Fix in the API: Re-check passes the current status through; the stale note is removed before being added again; a test saves twice and asserts one "stale". Lesson: a default argument is a hidden decision; when you reuse a function, check what its defaults do in the new place. (The Streamlit page still has both quirks.)
- **Phase 5: browser testing at two widths found 5 layout bugs the type checker couldn't.** The letter's textarea scrolled inside a box (its height counted lines, not *wrapped* lines) → `field-sizing: content`; the search words were too wide (`size` counts characters, not pixels of a 44 px bold font) → same fix; at 375 px "Researched" and "Drafted" overlapped on the progress track; the postmark covered the subject; the big search sentence pushed the company below the fold. Plus one accessibility bug found by reading the accessibility tree: the subject input was announced as its own text, not "Subject". Lesson: check the real page at real sizes; screenshots and the accessibility tree find different bugs.
- **Phase 5: the fit-score cache would have gone stale after a search.** The Streamlit cache key was "profile count + latest research time", so a new search (more companies) kept old scores. The API's key also includes the company count, latest `last_seen` and the CV file's modified time.

## What I'd improve next
- Phase 5: jobs in a database table (survive restarts; history of what each run cost); Server-Sent Events instead of polling; generate the TypeScript types from FastAPI's OpenAPI schema; a login before this could ever leave localhost; Playwright end-to-end tests for the web flow; fix the two Streamlit quirks above (or retire Streamlit).
- Phase 4: pass a `log` function into each pipeline step instead of capturing stdout (needed before >1 user); tests for the judge's code checks and context assembly; CI (GitHub Actions running pytest on every push); measure drafting's in/out token split; phone grounding that treats `080...` and `+91 80...` as the same number.
- Phase 3: MMR (pick passages that are relevant AND different from each other); a different model as judge; keep draft history; ~~use the fit score to rank all companies before researching them~~ (done: `drafts rank`); fetch homepage meta descriptions for the 18 companies with none.
- Phase 2b: hybrid (pipeline first, agent only when the profile is thin); give the agent the homepage at the start; check the final URL's domain after redirects (both sides followed hasura.io → promptql.io); retry a step once on malformed output in 2a too; run each company 3× to average out noise.
- ~~Read each company's homepage to confirm it matches the name~~ → done in Phase 2a (code check + LLM verdict).
- Phase 2a: LLM-as-judge to catch *misread* quotes; Playwright for JavaScript-only sites; pipeline crawl + LLM (only ~15% faster, Amdahl's law); paid tier or fewer tokens per company for 10×; Ollama embeddings; a lockfile.
- Fuzzy name matching as a second dedupe check ("Fyle" on fyle.io and fylehq.com).
- LLM relevance check per industry (Ather Energy is EVs, not software).
- At scale: download regional OSM data once instead of querying a shared server; throttle LLM calls; skip websites verified recently.

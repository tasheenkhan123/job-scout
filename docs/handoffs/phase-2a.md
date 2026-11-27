# Handoff: Phase 2a: Company research (fixed pipeline)

**Date:** 2026-11-27
**Status:** done (tested on 9 companies; the full 109 were NOT run, which would take ~2 h of Groq quota)

## What was built
- `python -m job_scout.research <domain...>` / `--all <city> <industry> [--limit N] [--skip-done]` / `--search "<query>" [--domain d]` (`job_scout/research/__main__.py`).
  Fixed order per company: crawl → save pages → site check → [1 LLM call → grounding] → save profile → embed chunks.
- `job_scout/llm.py`: `RateLimiter` (sliding 60 s window: 30 requests + 8,000 tokens; estimates the prompt at ~4 chars/token, then records the real `usage.total_tokens`) + `_create_with_retry` (retries 429 / connection / 5xx only; exponential backoff 2,4,8… capped at 60 s + jitter; honours `Retry-After`; fails fast if asked to wait > 120 s = daily limit). The SDK's own retries are OFF (`max_retries=0`). Limits in `config.py` (`LLM_MAX_REQUESTS_PER_MIN`, `LLM_MAX_TOKENS_PER_MIN`, `LLM_MAX_ATTEMPTS`).
- `research/crawl.py`: `PoliteSession` (fetches robots.txt itself with our User-Agent: 4xx = allow all; honours `Crawl-delay`; 1 s between requests to the same site; 15 s timeout; 2 MB cap; UTF-8 first when no charset). `pick_links`: same-site homepage links, URL path match beats link text, link text only if ≤ 4 words, skips legal/login paths, ≤ 1 page per type, ≤ 7 pages. `html_to_text`: trafilatura → BeautifulSoup fallback if < 300 chars; adds "Emails on this page: …"; also returns `full_text` (menus + footer) for the site check only.
- `research/site_check.py`: company name (noise words like pvt/ltd/software removed, letters only) must appear in title + full text; suspicious words (gambling/parked) or no pages ⇒ `blocked` (no LLM call).
- `research/profile.py`: Pydantic `CompanyProfile` (site_match, what_they_do, products, clients, tech_stack, contacts); every `Fact` = value + source_url + quote. Context budget: homepage first, 4,000 chars/page, 18,000/company. `ground()`: source_url must be a crawled page; quote must be on it after normalising look-alikes (5 dash types, curly quotes, NBSP); split at `...` and every piece (≥ 3 words) must match; 85% longest-overlap tolerance; emails/phones checked by VALUE (phone: digits only, ≥ 6). Each item validated separately.
- `research/knowledge.py`: Chroma `PersistentClient` at `data/chroma/`, collection `company_pages` (cosine), embedder = Chroma default all-MiniLM-L6-v2 (ONNX, ~80 MB cached in `~/.cache/chroma`), swappable in `embedder()`. Chunks 800 chars / 150 overlap, header "Company (type page): ", IDs `<url>#<n>`, old chunks deleted per domain first. `search(query, domain, k)`.
- `db.py`: new tables `pages` (url PK, text) and `profiles` (domain PK, site_ok, site_flags, profile_json, facts_kept/dropped); `get_company`, `save_pages`, `save_profile` (upsert), `researched_domains`.
- `sources.toml` `[research]`: page budgets, keywords, skip words, suspicious words, name noise words.
- Results: Nilenso 11 facts / 0 dropped; Fenopix (canvasjs.com) 13/0; Exotel 12/0 (clients Swiggy, Uber, Slice…); Codemancers 10/0; Reckonsys 7/1; Hasura 3/0 (thin). BrillMindz blocked with no LLM call; Zeta rejected by the LLM (zetaglobal.com = New York marketing firm). Zero 429s; the throttle paced ~45 s between companies.

## Decisions made (and why)
| Decision | Chosen | Why | Alternatives considered |
|---|---|---|---|
| Rate limits | Own sliding-window throttle + own retry loop; SDK retries off | Explainable; one place owns retries; tokens/min (8,000) is the real limit | tenacity, SDK retries, token bucket |
| HTML → text | trafilatura + BeautifulSoup fallback | Fewer wasted tokens | BeautifulSoup only, html2text |
| Crawl scope | Homepage links matching keywords, ≤ 7 pages | Finds pages that exist | Guessed paths, sitemap.xml, LLM-chosen links (= 2b) |
| Wrong-site check | Code check (free, blocks spam) + LLM verdict in the same call; both must pass | Only meaning catches same-name companies | Code only, LLM only |
| Grounding | value + source_url + exact quote, verified in code | Hallucinated facts dropped automatically | Trust the model's sources, LLM-as-judge |
| Embeddings | Chroma default MiniLM (local ONNX) behind `embedder()` | Nothing to install or run | Ollama nomic-embed-text (installer needs her sudo password; the auto-mode classifier also blocked `curl … \| sh`), sentence-transformers, hosted API |
| Vector store | Embedded Chroma, 1 collection + metadata, IDs `<url>#<n>` | No server; idempotent | Client–server, in-memory, 1 collection per company |
| Storage | Page text in SQLite `pages`, profiles as JSON in `profiles` | Re-extract / re-check quotes without recrawling | JSON files |

## How to run it
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m pip install -r requirements.txt
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.research nilenso.com exotel.com
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.research --all bengaluru software --skip-done --limit 10
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m job_scout.research --search "voice APIs for banks"
```
About 1 company/minute (token budget). Don't pipe the output into `Select-Object -First N`: cutting the output short kills `wsl` and shows a fake "exit code 255".

## Known issues / shortcuts taken
- Grounding proves the words are on the page, not that the LLM read them right (Zeta "tech stack: NVIDIA Nemotron" came from a news headline). Facts can be junk (Reckonsys contact "Name Email Phone…").
- LLM output varies between runs (Reckonsys 15 facts on one run, 7 on the next).
- JavaScript-only sites give little text (Hasura). A real fix would be a headless browser (Playwright).
- Link picking is heuristic: Reckonsys "careers" = /blogs/, Nilenso "about" = /people/. Max 1 page per type; pages not linked from the homepage are missed.
- Name check can't tell same-name companies apart (handled by the LLM verdict) and could miss brands whose name never appears.
- Not done: Ollama embeddings; running all 109 companies; tests in the repo (offline tests live only in the scratchpad); `site_ok` isn't written back to `companies`.
- `requirements.txt` pins direct dependencies only, so pip still resolves chromadb's ~65 transitive packages (it took ~40 min on a slow, flaky connection). A lockfile (`pip freeze`/uv) would avoid that.

## Notes for the next phase (2b: agent version)
- Tools map onto what exists: `fetch_page` = `PoliteSession.fetch_html` + `html_to_text`; `list_links` = adapt `pick_links` (return all same-site links); `search_knowledge_base` = `knowledge.search`.
- Reuse `extract_profile`'s schema + `ground()` for the agent's final answer, so 2a vs 2b is a fair comparison: same grounding, same companies (Nilenso, Fenopix, Exotel, Codemancers, Reckonsys, Hasura, Zeta, BrillMindz). Compare facts kept/dropped, tokens, time, LLM calls.
- Agent loops eat tokens fast: with 8,000 tokens/min, cap steps and page text per step.
- Q&A: she understands chunks, vectors, overlap and the stacked-retries bug; she mixed up grounding (text match in SQLite) with RAG (Chroma search), and the 1 s crawl delay with the LLM throttle. She found the scale question and STAR hard: revisit with one quick question each (Amdahl's law: speed up the bottleneck; her prepared STAR story = "fact checker too strict" from LEARNING_NOTES). She prefers very short, simple explanations.

## Concepts learned this phase
- Throttling vs backoff; sliding-window rate limiter; jitter; Retry-After; retryable vs non-retryable errors
- robots.txt; polite crawling; boilerplate removal; character encoding / mojibake
- Structured output + grounding (format check ≠ truth check); token budget
- Embeddings; chunking + overlap; contextual chunk headers; vector DB; cosine distance; RAG
- Pipelining and Amdahl's law; pip dependency backtracking; exit codes ≠ cause
(full notes in LEARNING_NOTES.md)

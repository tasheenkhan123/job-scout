# Handoff: Phase 1: Company finder

**Date:** 2026-11-24
**Status:** done

## What was built
- `python -m job_scout.find <city> <industry>` (`job_scout/find.py`): runs the finder, upserts to SQLite, prints small/mid companies.
- `job_scout/companies/`:
  - `models.py`: Pydantic `Company` (name, website, city, industry, description, size, sources); `domain` is a property derived from `website`.
  - `normalize.py`: `clean_url()`, `domain_of()` (`https://www.Nilenso.com/x` → `nilenso.com`).
  - `sources/base.py`: `Source` Protocol (`name`, `find_companies(city, industry) -> list[Company]`) + `SourceError`. `sources/__init__.py`: registry by name.
  - `sources/osm.py`: Nominatim (city → relation id → area id) + Overpass (tags per industry from config). Backoff across 3 mirrors, 7-day cache in `data/cache/`.
  - `sources/llm_brainstorm.py`: one JSON-mode call per "angle"; each item validated separately; a failed angle doesn't drop the others.
  - `verify.py`: website must load (16 threads); keeps the final URL after redirects; reports cross-domain redirects.
  - `size_filter.py`: blocklist + LLM employee estimate (batched 40/call), thresholds in config (<200 small, <1000 mid).
  - `finder.py`: sources → dedupe → blocklist → verify → re-dedupe → blocklist → size. Returns ALL verified companies (large included).
  - `settings.py`: loads `sources.toml`.
- `job_scout/db.py`: `companies` table, `domain` PRIMARY KEY, upsert; `list_companies(..., exclude_sizes)` filters at read time.
- `job_scout/llm.py`: added `json_mode` to `ask()` and `ask_json()`.
- `sources.toml` (repo root): enabled sources, OSM endpoints/tags, LLM angles, blocklist, size thresholds, verify settings.
- Result (Bengaluru, software): run 1 from empty DB → 82 small/mid shown; run 2 → "29 new, 54 updated"; 117 rows = 117 distinct domains.

## Decisions made (and why)
| Decision | Chosen | Why | Alternatives considered |
|---|---|---|---|
| Sources | OSM (Overpass) + LLM brainstorm | Free; complementary (only 1 overlap in 117) | DuckDuckGo scraping, YC hidden API, Google Places/Clutch/LinkedIn (paid/forbidden) |
| Dedupe key | Normalised web domain | Names vary; every kept company has a website | Fuzzy name match, `tldextract` eTLD+1 |
| Save | PK on domain + `ON CONFLICT DO UPDATE` | Idempotent; keeps `first_seen` | Check-then-insert (race), `INSERT OR REPLACE` |
| Big-company filter | Blocklist + LLM employee *number*, cutoff in code | Her choice; model's own "mid" label was too generous | Blocklist only, LLM label only |
| Where to filter | At read time (store every verified company) | A later run can correct a size label | Filter before save (stale labels bug) |
| Interface | `typing.Protocol` | No inheritance needed | ABC |
| HTTP | `requests` + `ThreadPoolExecutor` | Simple; I/O-bound | httpx/asyncio, urllib |
| Naming | business area = `industry`, web = `domain` | "domain" meant two things | — |

## How to run it
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m pip install -r requirements.txt
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.find bengaluru software
```
DB: `data/job_scout.db` (gitignored, override with `DB_PATH`). Takes ~2–4 min; 3 LLM calls per run (2 brainstorm + ~3 size batches).

## Known issues / shortcuts taken
- Wrong-but-live websites pass verification (Zeta → zetaglobal.com, a different company). Hijacked/parked domains pass too (BrillMindz → dewi1001.com); cross-domain redirects are only *printed* for manual review, not stored.
- Same company on two domains isn't merged ("Fyle": fyle.io + fylehq.com).
- LLM sizes are rough and flip between runs (last non-unknown estimate wins).
- Relevance is weak: LLM includes non-software firms (Ather Energy). OSM "software" = `office=it|software` only (~42 with websites in Bengaluru).
- One `industry` per company; a re-search under another industry overwrites it. `sources` is a comma string, not a join table.
- City is stored as typed, lower-cased ("bangalore" ≠ "bengaluru").
- Verification flakes: a site can time out one run and load the next (exotel.com did).
- Still no general retry/throttle in `llm.py` (fine for 3–5 calls; needed in Phase 2).
- No automated tests yet (planned in Phase 4: dedupe + normalisation are the obvious first ones).

## Notes for the next phase
- Phase 2a input: `SELECT * FROM companies WHERE size != 'large'` (or `db.list_companies(..., exclude_sizes=["large"])`). `website` is the final URL after redirects.
- Crawling each homepage should also confirm the company name appears on it: fixes the wrong-site / hijacked-domain issues above. Consider a `verified` / `flags` column.
- Add retry + backoff + throttling to `llm.py` before bulk calls (Groq ~30 req/min). She found the rate-limit and scale questions hard: teach them with the real code.
- Run Python in WSL from **PowerShell**, not Git Bash (Git Bash rewrites `/home/...` paths).
- Q&A: strong on idempotency (term + analogy) and the "filter before save" bug story. Needed help with the end-to-end pipeline order (Q1) and the scale question (Q4): revisit both at the start of Phase 2 with one quick question each. She thought Pydantic detects DB duplicates: it doesn't (the PK + upsert does); re-check this.

## Concepts learned this phase
- API vs scraping; adapter pattern; `Protocol` vs ABC
- Normalisation; deduplication (dict, O(n)); merge rules
- Idempotency; upsert; primary key; `COALESCE`/`NULLIF`
- Geocoding (Nominatim); Overpass; exponential backoff; caching
- Hallucination; JSON mode; defensive per-item validation; format check ≠ truth check
- Concurrency for I/O (threads, GIL); bottleneck analysis for scale questions
- Store facts, filter at read time
(full notes in LEARNING_NOTES.md)

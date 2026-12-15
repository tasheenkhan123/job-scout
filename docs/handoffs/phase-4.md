# Handoff: Phase 4: Polish and interview prep

**Date:** 2026-12-16
**Status:** done. The one-flow UI works end to end (tested on Searce: search → research → draft, 14/14 checks), 41 offline
tests pass, README + cost estimate written. Live mock interview offered, not done yet (Phase 4 questions are in
`docs/interview-qa.md`). Phase 3 leftover still open: the top-10 drafts wait for her updated resume (see phase-3.md).

## What was built
- `job_scout/app.py`: entry point. `st.navigation` menu with two pages; run this instead of `review_app.py`.
- `job_scout/find_page.py`: 1 Search (saved companies, or "Run a new search" = `find_companies` + `upsert_companies`)
  → 2 Companies table, best fit first (`drafts.rank.rank`, cached with `st.cache_data` keyed on profile count + latest
  research time) → 3 Profile, or "Research this company" (`research_one`) → 4 "Write the draft →" opens the review page
  via `st.switch_page("review_app.py", query_params={"domain": ...})`. `run_logged()` captures each step's printed log
  (`redirect_stdout`), time, LLM calls and tokens (in/out) and shows them on the page. No pipeline logic in the UI.
- `job_scout/review_app.py`: opens the company named in the URL (`?domain=`) and writes the choice back to the URL;
  Regenerate's log now ends with a cost line.
- Error handling: `research/crawl.py` `_get_with_retry`: 1 retry (`[research] retries` in sources.toml) on timeout,
  connection error, 429, 500/502/503/504, honouring Retry-After (cap 30 s); no retry on 403/404/SSL. `fetch_html` sets
  `session.last_error` ("blocked: HTTP 403 (the site refuses bots)", "timed out ...") used in `skipped` and by the agent's
  tool error. `companies/verify.py`: 1 retry on timeout only. `llm.DailyLimit(RuntimeError)`: `research_one` re-raises
  it; the `--all` batch stops on it, and catches any other exception per company (logs, continues, lists failures).
- `llm.usage` now also has `prompt_tokens` / `completion_tokens`.
- Bug fix found by a test: `research/profile.py` `_piece_on_page` also compares quotes with punctuation removed (a comma
  dropped mid-quote used to reject true facts). Existing profiles unchanged; re-research would keep a few more facts.
- Tests: `tests/conftest.py` (blocks all sockets), `test_dedupe.py` (normalise, dedupe, blocklist, sizes, idempotent
  upsert in `:memory:` SQLite), `test_grounding.py` (quote checks both directions, ground(), extract_profile with a faked
  `llm.ask_json`), `test_errors.py` (retry rules with a fake HTTP session). `pytest.ini`; `pytest==9.0.2` in
  requirements.txt (installed in the WSL venv).
- `README.md` (pitch, Mermaid architecture diagram, setup, run, cost, limits), `docs/cost-estimate.md`.
- `LEARNING_NOTES.md`: pitch filled in, Phase 4 decisions + concepts + bugs + improvements. `docs/interview-qa.md`: Phase 4 Q1-Q7.

## Decisions made (and why)
| Decision | Chosen | Why | Alternatives considered |
|---|---|---|---|
| UI shape | Multi-page Streamlit; Phase 3 review page reused | Drafting lives in one place | One big page; FastAPI + React |
| UI logs | `redirect_stdout` around existing functions | No rewrite of working code | `log` parameter everywhere (better for >1 user) |
| Page hand-over | URL query param | session_state hand-over lost the value; URL survives refresh | session_state |
| Company picker | Selectbox under a read-only table | Simple, testable | Clickable table rows (`on_select`) |
| Retries | Temporary errors only, once | Permanent errors never recover; be polite | tenacity; retry all |
| Tests | Offline pytest, monkeypatch fakes | Fast, free, deterministic | Live LLM tests |

## How to run it
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m streamlit run job_scout/app.py --server.headless true --browser.gatherUsageStats false --server.port 8501 --server.address 127.0.0.1
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m pytest
```
Open http://localhost:8501. Start the server in the background. First page load takes ~10 s (Chroma + MiniLM).

## Results
- Searce (searce.com, fit 0.47, mid, AI consulting): research 18 s, 1 call, 4,035 tokens (2,749 in / 1,286 out), 14 facts,
  0 dropped; draft passed 14/14 on attempt 1. Draft is a TEST (CV out of date): proof paragraph repeats the hook.
- Tests: 41 pass in ~2 s. First run: 4 failures = 3 test bugs + 1 real grounding bug (fixed).
- Cost: 1 search + research 50 + draft 10 ≈ 405k tokens ≈ $0.12-0.19 paid (Groq price sources disagree), 2-3 days free.

## Known issues / shortcuts taken
- "Run a new search" was NOT run from the UI this session (saves ~25k tokens); it calls the same `find_companies` as the CLI.
- `redirect_stdout` is process-wide: fine for one local user, logs would mix with several.
- Search token cost (~25k) is an estimate; drafting's in/out split is assumed 2/3 in (the UI now shows real numbers).
- Phone grounding: `080-...` vs `+91 80 ...` are different digits, so the domestic form gets dropped.
- Drafts still stiff (proof repeats hook); all 3 RAG chunks often match the same strength (MMR idea from Phase 3).
- No CI; tests don't cover judge code checks or context assembly.

## Notes for the next session
- The project's phases are all ticked. Open items: (1) her resume update → `drafts cv` → draft the top 10 (phase-3.md has
  the command), review in the app; (2) optional live mock interview from `docs/interview-qa.md`.
- Groq usage today: ~1 research + 1 draft (~15k tokens).

## After Phase 4 (same day, her request)
- New resume parsed (`C:\Users\tashe\Downloads\Tasheen Khan - Resume.pdf`): 3 projects, 31 skills, 0 warnings. Job Scout is
  now ON the PDF, so `data/cv_extra.md` was renamed `cv_extra.md.old` (else it's counted twice). Old cv.json backed up
  as `data/cv.json.bak-2026-12-16`. `drafts draft` now stops on `llm.DailyLimit`. Top-10 drafts written with the NEW CV
  (log: `data/drafts_top10.log`). 14/14: Mantra Labs, Codemancers, Akridata (1st try), Wobot, Avaamo, SigTuple.
  Reckonsys 13/14, Unbxd 12/14, Nilenso 10/14 (rewrite came out worse; check it). Zymr was still running at handoff:
  see the end of the log. NONE approved yet: she reviews/edits/approves each in the app (nothing is sent).
- Next: Phase 5 (Next.js + Tailwind frontend over a small FastAPI API) in a NEW session, proposed as a card; uses the
  `frontend-design` plugin (installed). Wording tips for her resume: "for no clear accuracy gain"; "14-check quality
  gate (code + LLM judge)".
- UI redesign (she disliked the look): `.streamlit/config.toml` light theme (indigo accent); Find page = summary metrics,
  search bar, filterable table with fit bars + clickable rows, company card with progress track and actions; review page
  = header badges, email tabs (Edit / Preview & copy / Checks), facts + RAG tabs, back link. Checked at 1440 px wide.

## Concepts learned this phase
- Unit tests, fixtures, monkeypatch/test doubles, offline tests; a failing test has two suspects (test or code)
- Transient vs permanent errors, Retry-After, fail soft per item / hard on shared limits
- Multi-page Streamlit, URL query params as state, cache with a version key
- Cost accounting (input vs output tokens), cost vs throughput on a free tier
(full notes in LEARNING_NOTES.md)

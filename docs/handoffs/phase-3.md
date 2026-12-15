# Handoff: Phase 3: Personalised email drafter

**Date:** 2026-12-11
**Status:** code done; moved on to Phase 4 at her request (2026-12-16). The top 10 are chosen and ALL researched.
Still open (do these whenever her updated resume is ready, in any later session): re-parse the CV, draft the top 10,
she reviews/approves in Streamlit. The live Q&A was skipped at her request: all Phase 0-3 questions with model answers
are in `docs/interview-qa.md` instead (Phase 2b + 3 marked "not practised live yet").

## What was built
- `job_scout/drafts/cv.py`: reads the CV (pypdf for PDF) + `data/cv_extra.md` (Job Scout project text, not on her PDF yet),
  removes phone/email by regex BEFORE the LLM sees it (data minimisation), 1 LLM call fills Pydantic `CV`
  (name, links, education, skills, projects[name, what, tech, highlights], activities, strengths 3-5). Email put back by code.
  `check()` = light grounding: every skill/project name must appear in the CV text (letters only; PDF text loses spaces).
  Saved to `data/cv.json` (gitignored; she can edit it).
- `job_scout/drafts/context.py`: `Context` = grounded profile facts from SQLite (what_they_do, products, clients, tech_stack;
  numbered F1..) + RAG chunks (C1..): one Chroma search per CV strength inside that company's `company_pages`, merged,
  deduped, k=3 closest overall; each chunk remembers which strength matched + its distance. `short_name` for the greeting.
- `job_scout/drafts/writer.py`: prompt = pick the fact with the strongest link to one of her projects; shape hook -> proof -> ask
  (3 paragraphs, exactly one question); project details ONLY from CV highlight lines; "if the link is weak, say so honestly";
  never invent her habits/needs. Returns JSON {subject, body, company_facts_used, cv_items_used}. Code adds the greeting if
  missing and the signature (`signature()`, `full_text()`): "model suggests, code decides". `tidy()` swaps look-alike chars.
- `job_scout/drafts/judge.py`: 7 code checks (length 90-150 words, banned phrases from `sources.toml [drafts]`, company named,
  no placeholders, no "!", subject <= 9 words, 3-4 paragraphs) + 7 LLM checks, yes/no + reason each (specific_hook,
  subject_specific, company_claims_true, cv_claims_true, relevant_link, one_clear_ask, tone). Strict system prompt ("when in
  doubt FAIL"). A rule the judge skips counts as failed.
- `job_scout/drafts/drafter.py`: `draft_one()` = context -> write -> judge -> if any check fails, ONE rewrite with the judge's
  notes -> judge; keeps the attempt with fewer problems; each call retried once on Groq 400 / bad JSON; saves to SQLite.
- `job_scout/db.py`: new table `drafts` (domain PK, subject, body WITHOUT signature, status draft/approved, checks_json,
  context_json, attempts, updated_at) + `save_draft`, `get_draft`, `set_draft_status`, `list_draftable`.
- `job_scout/review_app.py`: Streamlit. Sidebar = companies with a usable profile (icons, approved progress). Left = profile
  facts with source links, contact emails, the 3 RAG passages (matched strength + distance). Right = editable subject/body,
  Save edit (re-runs code checks; marks LLM checks "stale"), Re-check with judge (1 call), Regenerate (2-4 calls, shows log),
  Approve/Unapprove, copy box with signature. Never sends anything. New SQLite connection per re-run (thread rule).
- CLI `python -m job_scout.drafts cv <path> | draft <domain...> | draft --all | list | rank [--top N]`.
- `job_scout/drafts/rank.py` (session 2): FREE fit ranking. Embeds each company's researched `what_they_do` (else the
  Phase 1 description) + `cv.strengths` + `[drafts] rank_targets` with local MiniLM; score = cosine similarity to the
  CLOSEST query (max, not mean: one strong link is enough). Skips large + site_ok=0. 18 companies have no text at all.
  A generic target ("software products ... small team") was tried and dropped: it matched every agency ~0.5.
- `review_app.py` (session 2): contact emails not on the company's own domain are shown as a warning, not as
  "email to send to" (SigTuple's page shows example addresses ananya@hospital.com, meena@diagnostics.com).
- `requirements.txt`: `pypdf==7.3.1`, `streamlit==1.68.0` (installed in the WSL venv). `sources.toml`: `[drafts]` section.

## Decisions made (and why)
| Decision | Chosen | Why | Alternatives considered |
|---|---|---|---|
| CV input | LLM parses once -> `data/cv.json`, phone/email redacted first | Small prompts, strengths drive RAG, judge checks claims against it | Hand-written cv.yaml; raw CV in every prompt |
| Retrieval | Profile facts + 1 search per strength, keep 3 closest | Free (local embeddings); says WHICH strength matched | Profile only; 8 chunks (bigger, noisier) |
| Judge | Code checks + LLM checklist (yes/no + reason), 1 rewrite | Countable rules free and exact; meaning needs an LLM; checklist > 1-10 score | Judge only flags; code only |
| Rewrites | Max 1, keep the better attempt | Daily quota; a failing draft is shown with notes, not hidden | Loop until pass |
| Signature/greeting | Added by code | Fixed text: the model forgot it in test 1 | Ask the model |
| Review UI | Streamlit, bound to 127.0.0.1 | Real page, demos well; localhost only = not reachable from Wi-Fi | CLI review |

## How to run it
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.drafts cv "/mnt/c/Users/tashe/Downloads/Tasheen_Khan__Resume.pdf.pdf"
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.drafts draft nilenso.com
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -m streamlit run job_scout/review_app.py --server.headless true --browser.gatherUsageStats false --server.port 8501 --server.address 127.0.0.1
```
Then open http://localhost:8501 (works from Windows). Run the server in the background; writing `.claude/launch.json` was
blocked by the auto-mode safety check, so start it with the command above and open the URL with preview_start.

## Results so far
- CV: 4 projects (Siftly, Sahaaya, VESPER, Job Scout), 36 skills, 0 grounding warnings.
- Test 1 (Nilenso) passed 12/12 but was bad (no sign-off, one paragraph, two asks, generic hook/subject): judge leniency /
  self-preference bias. Calibrated by re-judging that known-bad draft with the stricter judge: it then failed 5 checks, the right ones.
- Writer hallucinated links ("I often need real-time sales charts"; "diagnostic tools give real-time insights"): caused by
  "make the link explicit". Fixed with honesty rules + cv_claims_true covering every paragraph.
- Fenopix final draft: 14/14 via the UI Regenerate button (works end to end). Still stiff; weak fit (best chunk distance
  0.79 vs Nilenso 0.50). Nilenso stored draft is from an older prompt (13/14): regenerate it.
- Cost: ~4 calls (~20k tokens) per company, ~1-3 min (rate-limit pacing; some 429 retries, handled). Today used a lot of the
  ~200k/day quota.

## Top 10 (chosen session 2, all researched; facts kept in brackets)
Mantra Labs mantralabsglobal.com (11), Codemancers codemancers.com (14), Nilenso nilenso.com (12), Reckonsys
reckonsys.com (11), Akridata akridata.ai (6), Wobot wobot.ai (3: thin), Unbxd netcoreunbxd.com (7), Avaamo avaamo.ai
(7; HQ Los Altos CA: check a Bengaluru office), SigTuple sigtuple.com (10), Zymr zymr.com (12).
Spare: NetBramha netbramha.com (11, design studio). Failed: DhiWise (site now shows "Rocket": site check refused it),
RazorThink (JavaScript-only site, 20 chars of text). Dropped by hand from the ranking: atom.com (domain marketplace,
not Niki.ai), ZestMoney (shut down), Playment/Telus + Haptik (owned by big firms), Turing (talent marketplace),
ZebPay/WazirX (crypto; only matched "payments").
Research used ~10 LLM calls on 2026-12-11. Drafting 10 = ~200k tokens = about one day's free quota: maybe split over 2 days.
Command when the CV is ready:
`... -m job_scout.drafts cv "<new pdf>"` then
`... -m job_scout.drafts draft mantralabsglobal.com codemancers.com nilenso.com reckonsys.com akridata.ai wobot.ai netcoreunbxd.com avaamo.ai sigtuple.com zymr.com`

## Known issues / shortcuts taken
- Drafts still a bit stiff/listy; proof paragraph tends to copy CV highlights. Judge is the same model as the writer.
- Her CV is OUT OF DATE: Siftly text describes an old version (Tavily, Tesseract; the real repo uses SerpApi + Supabase,
  live demo shiftly-alpha-rouge.vercel.app). VESPER on the CV (Spring Boot, PostgreSQL, Stripe, Resend) does NOT match the
  local code (Express + MongoDB) and the GitHub repo is a fork of a friend's. Drafts mention these claims: don't send until fixed.
- All 3 chunks often come from the homepage and overlap (fix idea: MMR = relevant but different chunks).
- One draft per company, no history. Approve is a flag only (nothing is sent: out of scope by design).
- Non-ASCII hyphens: LLM output uses U+2011; `tidy()` fixes drafts, cv.json still has them (harmless).

## Notes for the next session
- She wants to finish the project quickly (before her Claude subscription ends): keep moving, decide technical choices
  yourself, explain in 1-2 short lines with an analogy. She asked to put Q&A questions in a file rather than run them live.
- Phase 3 leftovers (not blocking Phase 4): final drafts after her resume update (command above); she reviews in
  Streamlit (`--server.address 127.0.0.1`). Her resume fixes: add Job Scout, rewrite Siftly from its README (SerpApi +
  Supabase, live demo), keep only her own part of VESPER or drop it, fix typos. No draft is sendable before that.
- Outside this project (her own time): VESPER = add 2-3 features in her own commits, then describe only her part.

## Concepts learned this phase
- Context assembly; RAG per strength; distance as a free fit score
- Prompt engineering: fixed shape, numbered sources, concrete checkable rules, honest weak links
- LLM-as-judge: checklist > score; calibrate with a known-bad example; leniency / self-preference bias
- Code checks vs LLM checks ("model suggests, code decides"); hallucinated links
- Fit ranking with embeddings (max similarity); a query that matches everything ranks nothing
- Grounding proves where a fact came from, not what it means (example emails)
- Human in the loop; data minimisation (PII redaction); Streamlit re-run model + session_state; SQLite thread rule;
  binding a server to 127.0.0.1
(full notes in LEARNING_NOTES.md)

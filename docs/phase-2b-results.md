# Phase 2b results: pipeline (2a) vs agent (2b)

**Date:** 2026-11-27 · **Model:** Groq free tier `openai/gpt-oss-120b` · **Run:** `python -m job_scout.research.compare`
(raw data: `data/compare/results.json`, gitignored)

**Fair test:** both sides use the same crawler rules (robots.txt, 1 s delay), the same site check, the same
extractor prompt, the same `ground()` fact check and the same token counter. The ONLY difference is
**who picks the pages**: 2a = keyword rules in code; 2b = the LLM, using `list_links` / `fetch_page` /
`search_knowledge_base` / `finish`. Before each run we wait for an empty rate-limit window, so neither side
pays for the other's tokens.

Agent caps: 8 steps, 3,000 chars of page text per fetch, stop if the conversation is over ~6,000 tokens,
stop after 2 failed steps.

## Results (2a / 2b)

| Company | Pages | LLM calls | Tokens | Time (s) | Facts kept | Dropped | Same / only 2a / only 2b | Agent stopped because |
|---|---|---|---|---|---|---|---|---|
| Nilenso | 3 / 2 | 1 / 7 | 2,559 / 7,342 | 13 / 12 | 12 / **15** | 0 / 0 | 8 / 3 / 5 | finish() |
| Fenopix (canvasjs.com) | 2 / 2 | 1 / 5 | 2,408 / 8,218 | 7 / 14 | **15** / 12 | 0 / 0 | 10 / 4 / 1 | replied without a tool (+1 malformed tool call) |
| Exotel | 5 / 3 | 1 / 6 | 4,432 / 14,699 | 12 / 68 | 8 / **9** | 0 / 0 | 2 / 5 / 6 | finish() |
| Codemancers | 4 / 1 | 1 / 2 | 4,466 / 3,363 | 11 / 6 | **14** / 7 | 1 / 0 | 2 / 11 / 4 | **2 malformed tool calls** |
| Reckonsys | 5 / 3 | 1 / 7 | 5,327 / 19,684 | 13 / 134 | **11** / 4 | 0 / 0 | 1 / 9 / 2 | replied without a tool; **skipped the homepage → wrongly judged "not this company"** |
| Hasura | 3 / 2 | 1 / 9 | 1,845 / 12,221 | 7 / 69 | 3 / 3 | 0 / 0 | 0 / 2 / 2 | **step cap**: guessed 3 URLs that 404'd |
| Zeta (zetaglobal.com) | 3 / 3 | 1 / 7 | 4,044 / 11,195 | 9 / 66 | 6 / 7 | 0 / 0 | 4 / 1 / 2 | replied without a tool (both rightly said: wrong company) |
| BrillMindz (spam site) | 1 / 1 | **0** / 2 | **0** / 1,756 | 4 / 4 | 0 / 0 | 0 / 0 | – | finish(): "gaming portal" |
| **Total** | | **7 / 45** | **25,081 / 78,478** | **76 / 373** | **69 / 57** | **1 / 0** | | |

(The Reckonsys 2a row is a re-run: the first 2a try crashed on a Groq "Failed to generate JSON" 400; see Reliability.)

## What the numbers say

**Cost: the agent is about 3× the tokens, 6× the LLM calls and 5× the time.**
- Every agent step re-sends the whole conversation, so tokens pile up step by step (Reckonsys: 7 steps = 19,684 tokens).
- Most of the extra time is waiting on the 8,000 tokens/min limit, not thinking: a big agent run needs more than a minute's budget.
- Spam site: the pipeline's code check blocked it for **0 LLM calls**; the agent spent 2 calls to reach the same answer.

**Accuracy: no winner overall, but they find DIFFERENT facts.**
- Grounding kept both honest: 1 dropped fact (2a) vs 0 (2b). Neither invented facts that survived.
- The agent won where the useful page has a name the keyword rules don't know: Nilenso's `/work/` (5 case studies;
  2a read `/people/` and `/jobs/` instead), Exotel (4 named clients: Swiggy, Slice, Redcliffe Labs, Uber vs 1).
- The agent lost where it broke down (Codemancers: malformed tool calls, read 1 page) or skipped a step the pipeline always
  does (Reckonsys: never fetched the homepage, so the extractor couldn't see the company's name → wrong "site doesn't match").
- Every real site has "only 2b" facts: the agent's value is reaching pages the rules miss.

**Reliability: the agent has many more ways to fail.**
- 45 LLM calls instead of 7 = more chances for a bad output. Seen: 3 malformed tool calls (Groq 400 "Parsing failed"), one of
  them a tool that doesn't exist (`repo_browser.open_file`: the model "remembered" a tool from its training).
- Wasted steps: searching the knowledge base before reading anything; guessing URLs (`/company`, `/graphq`) instead of using
  `list_links`; a mistyped domain (`niloso.com`, caught by our same-site check).
- Stop condition: 4 of 8 runs ended with a plain reply instead of `finish()`. Without the "no tool call = done" rule they'd hang.
- The pipeline failed once too (a JSON-mode 400 on Reckonsys), but one call = one place to fail.

## Caveats (be honest about the evidence)
- 8 companies, **one run each**. LLM output varies: Reckonsys 2a has given 7, 15 and 11 facts on three runs. So fact-count
  differences of ±3 are noise. The cost differences (3× tokens, 6× calls) showed up on all 7 real sites, so those are solid.
- "Same / only" uses rough text matching ("Swiggy" ~ "Swiggy (food delivery)").
- Both sides followed Hasura's redirect to promptql.io (another domain). Neither checks the final URL's domain.

## So, when does an agent beat a pipeline?
**Agent wins** when you can't write the rules in advance: unusual site layouts, deep pages (one case study), open-ended
questions, and when finding the right page is worth 3× the cost.

**Pipeline wins** when the steps are predictable, at scale (cost and rate limits multiply per company), when reliability
matters (fewer LLM calls = fewer failures), and for cheap guards a rule can do (spam check, "always read the homepage").

**Best of both (what I'd build next):** run the cheap pipeline first, and only call the agent when the profile comes back thin
(e.g. no clients or < 5 facts), giving it the homepage up front so it can't skip it. Most companies then cost 1 call; only
the hard ones pay the agent price.

# Handoff: Phase 2b: Company research (agent version)

**Date:** 2026-11-27
**Status:** done (agent built; 2a vs 2b compared on the 8 test companies; results in `docs/phase-2b-results.md`)

## What was built
- `job_scout/research/agent.py`: hand-written agent loop (no framework). Native tool calling, 4 tools:
  `fetch_page(url)` (PoliteSession + html_to_text; same-site only; shows 3,000 chars; full page added to the scratch KB),
  `list_links(url)` (all same-site links, max 60, marks "already read"), `search_knowledge_base(query)` (Chroma collection
  `agent_pages`: only pages THIS run fetched, k=3), `finish(reason)`. Tools return errors as text. Stops on finish(), a reply
  with no tool call, 8 steps, conversation > ~6,000 tokens, or 2 failed steps (Groq 400 "Parsing failed"/"tool call validation
  failed"; `llm.ReplyCutOff`). Steps use `reasoning_effort="low"`, max 1,200 reply tokens. Then the SAME `check_site` +
  `extract_profile` + `ground()` as 2a on the agent's pages (homepage sorted first). Saves nothing to SQLite.
- `python -m job_scout.research --agent <domain...>`: run the agent and print the profile.
- `job_scout/research/compare.py`: `python -m job_scout.research.compare [domains] [--redo] [--side both|pipeline|agent]`.
  Runs 2a then 2b per company; waits for an empty rate-limit window before each run (`llm.wait_until_idle()`); measures calls,
  tokens, seconds, pages, facts kept/dropped, fact overlap; saves after every company to `data/compare/results.json` (+ `.md`).
  Note: the 2a side really runs `research_one`, so it overwrites `pages`/`profiles` and re-embeds `company_pages`.
- `llm.py`: `chat(messages, tools, max_tokens, reasoning_effort)`; `usage` counter (calls, tokens); `estimate_tokens` now counts
  the whole request as JSON incl. tool definitions; `ReplyCutOff(RuntimeError)`; `wait_until_idle()`.
- `crawl.py`: `same_site_links()` split out of `pick_links` (pick_links output verified identical on Nilenso, Exotel, Reckonsys).
- `knowledge.py`: `collection(name)`, `add_page(...)`, `search(..., collection_name=)`. `profile.py`: `count_facts()`.
- Bug fix in 2a: `research_one` now also catches `openai.BadRequestError` (Groq "Failed to generate JSON" crashed it).

## Results (2a / 2b, totals over 8 companies)
LLM calls 7 / 45 · tokens 25,081 / 78,478 (~3×) · time 76 / 373 s (~5×, mostly rate-limit waits) · facts kept 69 / 57 ·
dropped 1 / 0. Agent better: Nilenso (found /work/), Exotel (4 named clients vs 1). Worse: Codemancers (2 malformed tool calls,
1 page), Reckonsys (never fetched the homepage → wrong "not this company"). Spam site: 0 calls (2a) vs 2 (2b).
Conclusion: agent wins when the right pages can't be predicted by rules; pipeline wins on cost, scale, reliability.
Best: hybrid (pipeline first, agent only when the profile is thin).

## Decisions made (and why)
| Decision | Chosen | Why | Alternatives considered |
|---|---|---|---|
| Tool-calling format | Native `tools=` + `tool_calls` | Trained for it; the standard | JSON in the prompt |
| Caps | 8 steps, 3,000 chars/page, ~6,000-token conversation cap, 2 errors | One request must fit 8,000 tokens/min | 6/2,000; 12/4,000 |
| Stop + final answer | finish() / no tool call / caps → 2a extractor + ground() | Fair test: only page choice differs | Agent writes the profile in finish() (too big for one request) |
| Agent KB | Scratch collection `agent_pages` | Fair; search inside long pages | All of Chroma (unfair: 2a data for free) |

## How to run it
```
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.research --agent exotel.com
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.research.compare
wsl -d Ubuntu --cd /mnt/c/Users/tashe/OneDrive/Documents/job-scout -- /home/tashe/.venvs/job-scout/bin/python -u -m job_scout.research.compare reckonsys.com --redo --side pipeline
```
The full compare took ~10–20 min (≈104k tokens). Groq's free tier likely also has a daily token cap (~200k/day for
gpt-oss-120b, not confirmed); compare.py saves per company, so a stop loses nothing.

## Known issues / shortcuts taken
- One run per company; LLM output varies (Reckonsys 2a: 7 / 15 / 11 facts). Treat ±3 facts as noise.
- Neither side checks the final URL's domain after a redirect (hasura.io/about → promptql.io/about was accepted by both).
- The agent can skip the homepage (`list_links` doesn't count as reading it). Fix idea: fetch it in code and put it in the first message.
- 2a has no retry on malformed model output (one 400 = failed company); the agent retries a step once.
- Fact overlap uses rough letter-containment matching.
- No tests in the repo yet (Phase 4).

## Notes for the next phase (3: email drafter)
- Use 2a's profiles + `company_pages` Chroma (the real KB). The agent is an experiment and saves nothing; if wanted, add the
  hybrid "agent only when thin" later (Phase 4 polish).
- Reckonsys 2a was re-run today (11 facts, site_ok true); the 2a profiles in SQLite are from today's compare run.
- She prefers very short, simple explanations with plain analogies.

## Concepts learned this phase
- Tool calling; agent loop; stateless API (re-send everything → token growth); caps/guardrails; stop condition
- Errors as tool results; tool arguments as untrusted input; tool hallucination
- Fair experiment (change one variable); noise vs signal; hybrid/escalation design
(full notes in LEARNING_NOTES.md)

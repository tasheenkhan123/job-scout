# Cost estimate: what does a Job Scout run cost?

**Date:** 2026-12-16 · **Model:** `openai/gpt-oss-120b` on Groq · **Question:** one search, research 50 companies, draft 10 emails.

## The measured numbers (per unit of work)

| Step | LLM calls | Tokens | Time | Where the number comes from |
|---|---|---|---|---|
| Search (find companies) | ~5 (2 brainstorm + ~3 size batches) | ~25,000 (**estimate**) | 2-4 min | Phase 1 handoff (calls); tokens not measured then |
| Research 1 company (2a pipeline) | 1 | **~3,600** (range 1,800-5,300) | ~10-20 s of work | 7 real sites in `docs/phase-2b-results.md` (25,081 tokens) + Searce today: 4,035 (2,749 in / 1,286 out), 18 s |
| Research 1 company (2b agent) | ~6 | ~9,800 | ~45 s | `docs/phase-2b-results.md` (78,478 tokens / 8 companies) |
| Draft 1 email (write + judge, maybe 1 rewrite) | 2-4 | ~10,000-20,000 | 1-3 min | Phase 3 handoff (~20k with a rewrite); Searce today passed on attempt 1 (2 calls) |
| Fit ranking, embeddings, crawling | 0 | 0 | seconds | local MiniLM embeddings; crawling is free but polite (1 s between requests) |

Output tokens include gpt-oss's hidden "thinking". Measured split for research: about **2/3 input, 1/3 output**.
I use the same split for drafting (not measured separately yet; the UI now shows it for every new draft).

## The scenario: 1 search + research 50 + draft 10

| Part | Tokens |
|---|---|
| Search | ~25,000 |
| Research 50 × 3,600 | ~180,000 |
| Draft 10 × 20,000 (worst case: every draft needs a rewrite) | ~200,000 |
| **Total** | **~405,000** (≈ 270k in / 135k out) |

### On the Groq free tier (what I use): $0, but it costs TIME
- Limits: **8,000 tokens/minute** and about **200,000 tokens/day**.
- 405k tokens = **about 2-3 days** of free quota (research 50 ≈ 1 day, drafting 10 ≈ 1 day).
- Within a day the per-minute limit sets the speed: research runs at about 1 company/minute (measured in Phase 2a),
  so 50 companies ≈ 50 minutes. The rate limiter (`llm.py`) waits instead of failing.
- When the daily quota runs out, `llm.DailyLimit` stops a batch cleanly (Phase 4) instead of marking the rest "failed".

### On a paid tier: well under $1
Groq charges input and output tokens at different prices. Sources disagree on the current price, so both are shown:

| Price per 1M tokens (in / out) | Source | 270k in | 135k out | **Total** |
|---|---|---|---|---|
| $0.15 / $0.60 | most pricing trackers ([groq pricing index](https://flexprice.io/pricing-index/groq)) | $0.04 | $0.08 | **~$0.12** |
| $0.33 / $0.71 | reported increase, Dec 2026 ([PricingSaaS](https://pricingsaas.com/news/article/groq-raised-gpt-oss-120b-and-20b-token-prices)) | $0.09 | $0.10 | **~$0.19** |

Not confirmed against Groq's own pricing page: check it before quoting a number in an interview.

## What this means (the interview answer)
- **Money is not the bottleneck, rate limits are.** The whole job costs under 20 cents on a paid tier, but 2-3 days on the free one.
  Paying buys *speed* (higher tokens/minute), not quality.
- **The agent (2b) would cost ~3× more**: 50 companies ≈ 490k tokens instead of 180k. Fine in dollars, painful in free-tier days.
  That's why the pipeline is the default and the agent is only worth it for the hard sites.
- **Drafting is the expensive step per company** (up to 20k vs 3.6k), because the judge re-reads everything and a failed
  draft is rewritten. That's why drafting is only done for the top 10 by fit ranking (free) rather than all 109.
- **At 1,000 companies:** research ≈ 3.6M tokens ≈ $1-2 paid, or ~18 days free. At that point you'd pay, cache crawled pages
  (already done: `pages` table), skip companies researched recently, and run the cheap pipeline first and the agent only on
  thin profiles.

## How to measure it yourself
- Find page: every Search/Research run shows `time · LLM calls · tokens (in / out)` (from `llm.usage`).
- Review page: Regenerate shows the same line in its log.

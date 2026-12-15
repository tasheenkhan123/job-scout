"""The drafting pipeline for one company (fixed order, like 2a: no agent needed here).

    context (SQLite facts + Chroma chunks) -> write -> judge -> [rewrite once with the judge's notes -> judge]
    -> save as 'draft'. She reviews, edits and approves on the review screen. Nothing is ever sent.

ONE rewrite, not "until it passes": a loop could burn the daily quota on a company whose facts are
too thin for a good email, and a draft that still fails is better shown to her WITH the judge's
notes than hidden. If a call fails (Groq 400 "Failed to validate JSON", bad JSON), it is retried
once; if the rewrite still fails, the previous draft is kept instead of losing everything.
"""

import json

import openai

from job_scout import db
from job_scout.drafts import context, judge, writer
from job_scout.drafts.cv import CV

MAX_ATTEMPTS = 2
MODEL_ERRORS = (ValueError, openai.BadRequestError)  # bad/invalid JSON from the model (ValidationError is a ValueError)


def _retry_once(fn, log):
    try:
        return fn()
    except MODEL_ERRORS as e:
        log(f"    model error, retrying once: {str(e)[:80]}")
        return fn()


def checks_to_json(checks: list[judge.Check], draft: writer.Draft) -> str:
    return json.dumps({"checks": [c.model_dump() for c in checks],
                       "company_facts_used": draft.company_facts_used, "cv_items_used": draft.cv_items_used})


def draft_one(conn, domain: str, cv: CV, log=print) -> tuple[writer.Draft, list[judge.Check]]:
    ctx = context.build(conn, domain, cv)
    log(f"  context: {len(ctx.facts)} facts, {len(ctx.chunks)} chunks")
    best = None  # (draft, checks, attempt)
    draft, problems = None, None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            draft = _retry_once(lambda: writer.write(cv, ctx, problems=problems, previous=draft), log)
            checks = _retry_once(lambda: judge.judge(draft, ctx, cv), log)
        except MODEL_ERRORS as e:
            if best is None:
                raise
            log(f"  attempt {attempt} failed twice ({str(e)[:60]}); keeping attempt {best[2]}")
            break
        problems = judge.problems(checks)
        log(f"  attempt {attempt}: {sum(c.passed for c in checks)}/{len(checks)} checks passed")
        for p in problems:
            log(f"    x {p}")
        if best is None or len(problems) < len(judge.problems(best[1])):
            best = (draft, checks, attempt)
        if not problems:
            break
    draft, checks, attempt = best
    db.save_draft(conn, domain, draft.subject, draft.body, checks_to_json(checks, draft),
                  context_json=ctx.to_json(), attempts=attempt)
    return draft, checks

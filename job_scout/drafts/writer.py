"""The writer: CV + company context -> one short email (1 LLM call).

Prompt engineering choices (each one fixes a typical cold-email failure):
  - A fixed 3-part SHAPE (hook -> proof -> ask) instead of "write a good email".
  - The model may only use NUMBERED facts (F1.., C1..) and the CV, and must say which it used,
    so the judge (and she) can trace every claim back to a source.
  - Rules are concrete and checkable ("90-150 words", "no exclamation marks"), not vibes ("be concise").
  - On a rewrite, the judge's notes are added as FEEDBACK: same prompt, one extra block.
"""

from pydantic import BaseModel

from job_scout import llm
from job_scout.companies import settings
from job_scout.drafts.context import Context
from job_scout.drafts.cv import CV
from job_scout.research.profile import _LOOKALIKES


class Draft(BaseModel):
    subject: str
    body: str
    company_facts_used: list[str] = []  # e.g. ["F1", "C2"]
    cv_items_used: list[str] = []  # e.g. ["Job Scout"]


SYSTEM = (
    "You write short cold emails from a student to small software companies. Plain, warm, direct, "
    "like a real person who did their homework. You only state facts you were given. You reply with JSON only."
)

PROMPT = """Write a cold email from {name} to {company}.

THE CANDIDATE (claim nothing about her that isn't listed here):
{cv}

{context}

WHAT SHE IS ASKING FOR: {ask}

First pick the ONE company fact or passage with the STRONGEST link to one of her projects
(not simply the first fact). The whole email is built around that link.

Shape: "Hi {company} team," then exactly 3 short paragraphs separated by blank lines:
1. Hook (1-2 sentences): that specific thing about the company (name the product, client, article or
   approach) and why it interests her, based ONLY on her CV (e.g. it relates to a project she built).
   Never invent her habits, needs or experience ("I often need...", "I have used..."). It must not fit
   any other company.
2. Proof (2-3 sentences): ONE project of hers (two only if both are short and clearly relevant) with a
   concrete detail of what she built, and the link to their work made explicit.
3. Ask (1 sentence): exactly ONE question, easy to say yes to, e.g. "Are you taking interns this year?"
Do NOT write a sign-off or signature: it is added automatically.

Rules:
- Body {min_words}-{max_words} words. Subject under 9 words, naming something specific to this company.
- Never invent names of people.
- No cliches or filler ("I hope this finds you well", "passionate", "caught my eye", "real-world problems",
  "I came across your company", "impressed", "excites me"), no exclamation marks, no flattery,
  no lists of their technologies.
- Describe her projects ONLY with the words of their highlight lines above. You may shorten them, but
  NEVER add features, numbers, technologies or uses that aren't written there.
- If the link between her work and theirs is weak, say so honestly (e.g. "I haven't used X yet, but...").
  An honest weak link beats an invented strong one. She is a student: don't overstate.

Reply with JSON: {{"subject": "...", "body": "...", "company_facts_used": ["F1", "C2"],
"cv_items_used": ["project names you used"]}}
{feedback}"""

FEEDBACK = """
A reviewer REJECTED your previous draft. Write a new one that fixes every problem below.
Problems:
{problems}

Previous draft:
Subject: {subject}
{body}"""


def cv_for_prompt(cv: CV) -> str:
    """The compact CV: what the writer needs, nothing else (no marks, no phone)."""
    lines = [f"Name: {cv.name}", f"Education: {cv.education}", f"Links: {', '.join(cv.links)}",
             f"Strengths: {'; '.join(cv.strengths)}", "Projects:"]
    for p in cv.projects:
        lines.append(f"- {p.name}: {p.what} Tech: {', '.join(p.tech[:8])}.")
        lines += [f"    * {h}" for h in p.highlights]
    lines.append(f"Activities: {'; '.join(cv.activities)}")
    return "\n".join(lines)


def signature(cv: CV) -> str:
    """Added by CODE, never by the LLM: it's always the same, so there's nothing for a model to decide
    (and the first test draft simply forgot it). 'The model suggests, the code decides.'"""
    github = next((link for link in cv.links if "github" in link.lower()), "")
    return "\n".join(["Best,", cv.name.split()[0].title(), github]).strip()


def full_text(body: str, cv: CV) -> str:
    return f"{body.rstrip()}\n\n{signature(cv)}"


def tidy(text: str) -> str:
    """gpt-oss likes look-alike characters (non-breaking hyphens, curly quotes). Plain ones only."""
    return text.translate(_LOOKALIKES).strip()


def write(cv: CV, ctx: Context, problems: list[str] | None = None, previous: Draft | None = None) -> Draft:
    cfg = settings.load()["drafts"]
    feedback = ""
    if problems and previous:
        feedback = FEEDBACK.format(problems="\n".join(f"- {p}" for p in problems),
                                   subject=previous.subject, body=previous.body)
    prompt = PROMPT.format(
        name=cv.name, company=ctx.short_name, cv=cv_for_prompt(cv), context=ctx.as_prompt_text(),
        ask=cfg["ask"], min_words=cfg["max_words"] - 60, max_words=cfg["max_words"], feedback=feedback,
    )
    raw = llm.ask_json(prompt, system=SYSTEM, max_tokens=cfg["llm_max_tokens"])
    draft = Draft.model_validate(raw)
    draft.subject, draft.body = tidy(draft.subject), tidy(draft.body)
    if not draft.body.lower().startswith("hi "):  # fixed text: code adds it, the model may forget it
        draft.body = f"Hi {ctx.short_name} team,\n\n{draft.body}"
    return draft

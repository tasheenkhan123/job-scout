"""The quality check: CODE checks what's countable, an LLM JUDGE checks what needs meaning.

LLM-as-judge = a second LLM call that grades the draft against a fixed checklist. Why a checklist
of yes/no questions instead of "rate this email 1-10": yes/no with a reason is more consistent
between runs, tells the writer exactly what to fix, and a human can check each verdict.
Known weaknesses: the judge is the same model as the writer (it can share its blind spots), and
it can be fooled; so she still reads every email (human in the loop).
"""

import re

from pydantic import BaseModel

from job_scout import llm
from job_scout.companies import settings
from job_scout.drafts.context import Context
from job_scout.drafts.cv import CV
from job_scout.drafts.writer import Draft, cv_for_prompt
from job_scout.research.site_check import name_variants


class Check(BaseModel):
    name: str
    passed: bool
    reason: str = ""
    by: str = "code"  # "code" or "llm"


# ---------- Code checks: free, exact, instant ------------------------------------------
def code_checks(draft: Draft, ctx: Context) -> list[Check]:
    cfg = settings.load()["drafts"]
    body_low = draft.body.lower()
    words = len(draft.body.split())
    hits = [p for p in cfg["banned_phrases"] if p in body_low]
    squashed = re.sub(r"[^a-z0-9]", "", body_low)
    domain_stem = ctx.domain.split(".")[0]
    named = any(v in squashed for v in name_variants(ctx.name)) or domain_stem in squashed
    placeholders = re.findall(r"\[[^\]]*\]|\{[^}]*\}|<[^>]*>|\bXXX\b", draft.body + " " + draft.subject)
    subject_words = len(draft.subject.split())
    lines = draft.body.strip().split("\n")
    rest = "\n".join(lines[1:] if lines[0].lower().startswith("hi ") else lines)  # skip the greeting
    paragraphs = [p for p in re.split(r"\n\s*\n", rest) if p.strip()]
    return [
        Check(name="length", passed=cfg["max_words"] - 60 <= words <= cfg["max_words"],
              reason=f"{words} words (limit {cfg['max_words'] - 60}-{cfg['max_words']})"),
        Check(name="no_cliches", passed=not hits, reason=f"banned phrases: {hits}" if hits else "none found"),
        Check(name="names_company", passed=named, reason="company named" if named else "company name missing"),
        Check(name="no_placeholders", passed=not placeholders,
              reason=f"placeholders: {placeholders}" if placeholders else "none"),
        Check(name="no_exclamations", passed="!" not in draft.body + draft.subject,
              reason="none" if "!" not in draft.body + draft.subject else "has '!'"),
        Check(name="subject_length", passed=1 <= subject_words <= 9, reason=f"{subject_words} words"),
        Check(name="three_paragraphs", passed=3 <= len(paragraphs) <= 4,
              reason=f"{len(paragraphs)} paragraph(s) after the greeting (want 3, separated by blank lines)"),
    ]


# ---------- LLM checks: meaning --------------------------------------------------------
CHECKLIST = {
    "specific_hook": "The first paragraph names one SPECIFIC thing about this company (a product, client, article "
                     "or approach) from the CONTEXT. FAIL if the sentence would still make sense sent to another "
                     "company, or if it uses filler like 'caught my eye' or 'real-world problems'.",
    "subject_specific": "The subject line names something specific to this company or to the link with her work. "
                        "FAIL for generic subjects like 'Internship inquiry'.",
    "company_claims_true": "Every claim about the company is supported by the CONTEXT.",
    "cv_claims_true": "Every claim about the candidate (what she built, used, needs or often does, in ANY paragraph) "
                      "is supported by the CV. FAIL for invented habits or needs ('I often need...') and for "
                      "project features not in the CV.",
    "relevant_link": "The email makes an explicit link between ONE of her projects and this company's work that an "
                     "engineer there would find convincing. FAIL if it just lists projects and says they 'align'.",
    "one_clear_ask": "It ends with exactly ONE clear, easy-to-answer question about: {ask}. FAIL if there are two asks "
                     "(e.g. a question AND a call request).",
    "tone": "It sounds like a real, confident student: plain and warm; not salesy, not begging, no flattery.",
}

SYSTEM = ("You are a strict reviewer of cold emails from students. Most drafts you see have problems. You check each "
          "rule independently, and when in doubt you FAIL it. When a rule fails you quote the problem. "
          "You reply with JSON only.")

PROMPT = """Review this cold email against the checklist.

THE CANDIDATE'S CV:
{cv}

CONTEXT ABOUT THE COMPANY (the only facts the email may use about them):
{context}

THE EMAIL:
Subject: {subject}
{body}

CHECKLIST:
{checklist}

Reply with JSON: {{"checks": {{"<rule name>": {{"pass": true or false, "reason": "one short sentence; if it fails,
quote the problem and say how to fix it"}}}}}} with one entry per rule name: {names}."""


def llm_checks(draft: Draft, ctx: Context, cv: CV) -> list[Check]:
    cfg = settings.load()["drafts"]
    checklist = "\n".join(f"- {name}: {rule.format(ask=cfg['ask'])}" for name, rule in CHECKLIST.items())
    raw = llm.ask_json(
        PROMPT.format(cv=cv_for_prompt(cv), context=ctx.as_prompt_text(), subject=draft.subject,
                      body=draft.body, checklist=checklist, names=", ".join(CHECKLIST)),
        system=SYSTEM, max_tokens=cfg["llm_max_tokens"],
    )
    checks = raw.get("checks") or {}
    out = []
    for name in CHECKLIST:  # a rule the judge skipped counts as FAILED, never as passed
        item = checks.get(name) if isinstance(checks.get(name), dict) else {}
        out.append(Check(name=name, passed=item.get("pass") is True,
                         reason=str(item.get("reason") or "judge gave no verdict"), by="llm"))
    return out


def judge(draft: Draft, ctx: Context, cv: CV) -> list[Check]:
    return code_checks(draft, ctx) + llm_checks(draft, ctx, cv)


def problems(checks: list[Check]) -> list[str]:
    return [f"{c.name}: {c.reason}" for c in checks if not c.passed]

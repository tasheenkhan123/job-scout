"""Turn crawled pages into a sourced company profile, using ONE LLM call per company.

GROUNDING: every fact must carry (a) the URL of the page it came from and (b) a short quote
copied word-for-word from that page. Then OUR CODE, not the LLM, checks the quote really is
on that page. Facts that fail are dropped. "The model says it has a source" is not proof;
finding the quote is. (Phase 1 lesson: a format check is not a truth check.)
"""

import re
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from job_scout import llm
from job_scout.companies import settings
from job_scout.research.crawl import Page


# ---------- The schema: what a profile looks like -------------------------------------
class Fact(BaseModel):
    value: str = Field(min_length=1)  # the fact in the model's own short words
    source_url: str  # which crawled page it came from
    quote: str = Field(min_length=3)  # exact words from that page that support it


class Contact(Fact):
    kind: Literal["email", "phone", "address", "contact_form", "person"]


class SiteMatch(BaseModel):
    matches_company: bool  # does this site belong to the company we found in Phase 1?
    reason: str


class CompanyProfile(BaseModel):
    site_match: SiteMatch
    what_they_do: Fact | None = None
    products: list[Fact] = []
    clients: list[Fact] = []
    tech_stack: list[Fact] = []
    contacts: list[Contact] = []


FACT_LISTS = {"products": Fact, "clients": Fact, "tech_stack": Fact, "contacts": Contact}

SYSTEM = (
    "You extract facts about a company from its own web pages. You only use what the pages say. "
    "You never guess or use outside knowledge. You reply with a JSON object only."
)

PROMPT = """Company we are researching (found by an earlier search, may be wrong):
  name: {name}
  city: {city}
  description: {description}

Below are pages from the website {website}. Each starts with === PAGE <url> ===.

First decide: does this website belong to THAT company (same name, plausibly the same business
and location)? A different company with a similar name, a parked domain or a spam page = false.

Then fill this JSON object. Every fact needs "source_url" (the exact url from a === PAGE line)
and "quote": 5 to 25 words COPIED EXACTLY from that page that support the fact: one continuous
passage, character for character. Don't fix typos, join sentences or rephrase. No quote, no fact.
{{
  "site_match": {{"matches_company": true, "reason": "one sentence"}},
  "what_they_do": {{"value": "one sentence", "source_url": "...", "quote": "..."}},
  "products": [{{"value": "product or service name: what it does", "source_url": "...", "quote": "..."}}],
  "clients": [{{"value": "client organisation name", "source_url": "...", "quote": "..."}}],
  "tech_stack": [{{"value": "a technology they use or build with, e.g. Python, React, AWS", "source_url": "...", "quote": "..."}}],
  "contacts": [{{"kind": "email|phone|address|contact_form|person", "value": "...", "source_url": "...", "quote": "..."}}]
}}
Rules: clients = organisations named as their customers (not partners, not investors).
tech_stack = specific named technologies only. Use [] or null when the pages don't say.
At most 8 items per list.

{pages}"""


def build_context(pages: list[Page]) -> str:
    """Pages as one text block, cut to the token budget: homepage first, each page capped,
    and stop when the company's total is reached (Groq free tier: 8,000 tokens/minute)."""
    cfg = settings.load()["research"]
    parts, total = [], 0
    for p in pages:
        room = min(cfg["chars_per_page"], cfg["chars_per_company"] - total)
        if room < 300:
            break
        block = f"=== PAGE {p.url} ({p.page_type}) ===\n{p.text[:room]}"
        parts.append(block)
        total += len(block)
    return "\n\n".join(parts)


# ---------- Grounding: does the quote really appear on that page? ---------------------
# Characters that LOOK the same but aren't: curly quotes, 5 kinds of dash/hyphen
# (U+2010 hyphen, U+2011 non-breaking hyphen, en dash, em dash, minus), invisible spaces.
_LOOKALIKES = str.maketrans({
    "’": "'", "‘": "'", "“": '"', "”": '"',
    "‐": "-", "‑": "-", "–": "-", "—": "-", "−": "-",
    " ": " ", " ": " ", "​": "",
})


def _norm(text: str) -> str:
    """Make harmless differences disappear before comparing: case, look-alike characters, spaces."""
    text = text.lower().translate(_LOOKALIKES).replace("…", "...")
    return re.sub(r"\s+", " ", text).strip()


def _no_punct(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text)).strip()


def _piece_on_page(q: str, t: str) -> bool:
    if q in t:
        return True
    # Phase 4 bug fix (found by a unit test): a comma dropped in the MIDDLE of a quote split it into two
    # ~50% halves, so the 85% rule below rejected a true fact. Punctuation carries no claim: compare without it.
    if _no_punct(q) and _no_punct(q) in _no_punct(t):
        return True
    # Tolerate tiny copy slips (a dropped comma): the longest exact overlap must cover
    # at least 85% of the quote. A made-up sentence won't get anywhere near that.
    match = SequenceMatcher(None, q, t, autojunk=False).find_longest_match(0, len(q), 0, len(t))
    return match.size >= 0.85 * len(q)


def quote_on_page(quote: str, page_text: str) -> bool:
    """The LLM sometimes quotes with an omission: "orders food on Swiggy ... chances are
    Exotel". That's honest quoting, so split at '...' and require EVERY piece to be on the
    page. Very short pieces (< 3 words) prove nothing, so they don't count as evidence."""
    t = _norm(page_text)
    pieces = [p.strip(" .,;:-") for p in _norm(quote).split("...")]
    pieces = [p for p in pieces if len(p.split()) >= 3] or [_norm(quote)]
    return all(_piece_on_page(p, t) for p in pieces)


def _url_key(url: str) -> str:
    return url.rstrip("/").lower()


def ground(fact: Fact, pages_by_url: dict[str, Page]) -> str | None:
    """None if the fact is grounded, else the reason it isn't."""
    page = pages_by_url.get(_url_key(fact.source_url))
    if page is None:
        return f"source_url is not a page we crawled: {fact.source_url}"
    # Emails and phone numbers are checkable EXACTLY: the value itself is the claim, so
    # finding it on the page is stronger proof than any quote (and enough on its own).
    if isinstance(fact, Contact) and fact.kind in ("email", "phone"):
        if fact.kind == "phone":
            needle, haystack = re.sub(r"[^0-9]", "", fact.value), re.sub(r"[^0-9]", "", page.text)
            if len(needle) < 6:
                return f"phone '{fact.value}' is too short to be a phone number"
        else:
            needle, haystack = _norm(fact.value), _norm(page.text)
        return None if needle in haystack else f"{fact.kind} '{fact.value}' not on {fact.source_url}"
    if not quote_on_page(fact.quote, page.text):
        return f"quote not found on {fact.source_url}: \"{fact.quote[:60]}\""
    return None


def count_facts(profile: CompanyProfile) -> int:
    """Facts that survived grounding (2a and 2b are counted the same way)."""
    return (profile.what_they_do is not None) + sum(len(getattr(profile, f)) for f in FACT_LISTS)


# ---------- Putting it together ---------------------------------------------------------
def extract_profile(company: dict, pages: list[Page]) -> tuple[CompanyProfile, list[str]]:
    """One LLM call -> validated, grounded profile. Returns (profile, dropped_fact_reasons)."""
    cfg = settings.load()["research"]
    prompt = PROMPT.format(
        name=company["name"],
        city=company["city"],
        description=company["description"] or "(none)",
        website=company["website"],
        pages=build_context(pages),
    )
    raw = llm.ask_json(prompt, system=SYSTEM, max_tokens=cfg["llm_max_tokens"])

    # Defensive parsing (same idea as Phase 1): validate each item on its own, so one
    # malformed fact is dropped instead of failing the whole profile.
    dropped: list[str] = []
    pages_by_url = {_url_key(p.url): p for p in pages}

    def keep(item, model) -> BaseModel | None:
        try:
            fact = model.model_validate(item)
        except ValidationError as e:
            dropped.append(f"malformed item ({e.error_count()} errors): {str(item)[:60]}")
            return None
        reason = ground(fact, pages_by_url)
        if reason:
            dropped.append(reason)
            return None
        return fact

    try:
        site_match = SiteMatch.model_validate(raw.get("site_match") or {})
    except ValidationError:
        site_match = SiteMatch(matches_company=False, reason="model gave no site_match verdict")

    what = keep(raw["what_they_do"], Fact) if raw.get("what_they_do") else None
    lists = {}
    for name, model in FACT_LISTS.items():
        items = raw.get(name) or []
        lists[name] = [f for f in (keep(i, model) for i in items if isinstance(i, dict)) if f]

    return CompanyProfile(site_match=site_match, what_they_do=what, **lists), dropped

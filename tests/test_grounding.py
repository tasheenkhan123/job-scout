"""Phase 2a: the extraction schema and the grounding check (is every quote really on its page?).

A checker can fail in TWO directions, so both are tested:
  - too strict: it throws away true facts (look-alike characters, "..." omissions)
  - too lenient: it lets invented facts through
The LLM is never called: `llm.ask_json` is replaced by a function returning a fixed reply.
"""

from job_scout import llm
from job_scout.research import profile as prof
from job_scout.research.crawl import Page

HOME = "https://nilenso.com/"
ABOUT = "https://nilenso.com/about"
PAGES = [
    Page(HOME, "home", "Nilenso", "Nilenso is a software cooperative in Bengaluru. We build reliable "
         "software for clients like Simple and Swiggy.\nEmails on this page: hello@nilenso.com"),
    Page(ABOUT, "about", "About", "Founded in 2013, we are employee-owned. Call us on +91 80 4123 4567."),
]
BY_URL = {prof._url_key(p.url): p for p in PAGES}


def fact(value, url, quote, model=prof.Fact, **kw):
    return model(value=value, source_url=url, quote=quote, **kw)


# ---------- quote_on_page: the core check -------------------------------------------------
def test_exact_quote_is_found():
    assert prof.quote_on_page("We build reliable software for clients", PAGES[0].text)


def test_case_spaces_and_lookalike_characters_are_forgiven():
    # curly apostrophe, non-breaking hyphen (U+2011), double spaces: same words, different bytes
    page = "Nilenso’s team is employee-owned and long-term."
    assert prof.quote_on_page("NILENSO'S  team is employee‑owned", page)


def test_quote_with_an_omission_needs_every_piece_on_the_page():
    text = PAGES[0].text
    assert prof.quote_on_page("a software cooperative in Bengaluru ... software for clients like Simple", text)
    assert not prof.quote_on_page("a software cooperative in Bengaluru ... we are the market leader worldwide", text)


def test_invented_quote_is_rejected():
    assert not prof.quote_on_page("We are the largest AI company in India", PAGES[0].text)


def test_tiny_copy_slip_is_tolerated_but_not_a_rewrite():
    text = "We build reliable software, for clients like Simple and Swiggy."
    assert prof.quote_on_page("We build reliable software for clients like Simple and Swiggy", text)  # dropped comma
    assert prof.quote_on_page("We build reliable software for clients, like Simple and Swiggy", text)  # moved comma
    assert not prof.quote_on_page("We build cheap apps for clients like Simple and Swiggy", text)
    assert not prof.quote_on_page("We build reliable software for clients like Simple and Uber", text)


# ---------- ground(): one fact -------------------------------------------------------------
def test_grounded_fact_passes():
    assert prof.ground(fact("Software cooperative", HOME, "a software cooperative in Bengaluru"), BY_URL) is None


def test_source_url_must_be_a_page_we_crawled():
    reason = prof.ground(fact("x", "https://nilenso.com/blog", "a software cooperative in Bengaluru"), BY_URL)
    assert "not a page we crawled" in reason


def test_url_matching_ignores_trailing_slash_and_case():
    assert prof.ground(fact("Founded 2013", "https://NILENSO.com/about/", "Founded in 2013"), BY_URL) is None


def test_email_is_checked_by_its_value_not_its_quote():
    real = fact("hello@nilenso.com", HOME, "an invented sentence around it", prof.Contact, kind="email")
    fake = fact("jobs@nilenso.com", HOME, "Emails on this page: hello@nilenso.com", prof.Contact, kind="email")
    assert prof.ground(real, BY_URL) is None
    assert "not on" in prof.ground(fake, BY_URL)


def test_phone_digits_must_match_whatever_the_formatting():
    # Same digits as "+91 80 4123 4567" on the page, written differently. (Limitation: the domestic
    # form "080-41234567" has DIFFERENT digits, a leading 0 instead of 91, and would be dropped.)
    ok = fact("(+91) 80-41234567", ABOUT, "Call us on", prof.Contact, kind="phone")
    short = fact("4567", ABOUT, "Call us on", prof.Contact, kind="phone")
    assert prof.ground(ok, BY_URL) is None
    assert "too short" in prof.ground(short, BY_URL)


# ---------- extract_profile(): schema + grounding together, with a fake LLM reply ---------
def test_extract_profile_keeps_good_facts_and_drops_bad_ones(monkeypatch):
    reply = {
        "site_match": {"matches_company": True, "reason": "name and city match"},
        "what_they_do": {"value": "Software cooperative", "source_url": HOME,
                         "quote": "Nilenso is a software cooperative in Bengaluru"},
        "clients": [
            {"value": "Swiggy", "source_url": HOME, "quote": "software for clients like Simple and Swiggy"},
            {"value": "Google", "source_url": HOME, "quote": "trusted by Google and Microsoft"},  # invented
            {"value": "No source"},  # malformed: fails the schema
            "just a string",  # not even an object: ignored
        ],
        "contacts": [{"kind": "fax", "value": "123", "source_url": HOME, "quote": "x y z"}],  # kind not allowed
    }
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: reply)
    company = {"name": "Nilenso", "city": "bengaluru", "description": None, "website": HOME}

    profile, dropped = prof.extract_profile(company, PAGES)

    assert profile.site_match.matches_company
    assert profile.what_they_do.value == "Software cooperative"
    assert [c.value for c in profile.clients] == ["Swiggy"]
    assert profile.contacts == []
    assert prof.count_facts(profile) == 2
    assert len(dropped) == 3  # invented quote, missing fields, bad contact kind
    assert any("quote not found" in d for d in dropped)


def test_missing_site_verdict_counts_as_not_matching(monkeypatch):
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"products": []})
    profile, _ = prof.extract_profile({"name": "X", "city": "c", "description": "", "website": HOME}, PAGES)
    assert profile.site_match.matches_company is False  # when unsure, the safe answer

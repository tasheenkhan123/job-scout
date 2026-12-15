"""Phase 1: normalisation (messy website -> one domain), deduplication, idempotent saves."""

import pytest

from job_scout import db
from job_scout.companies.finder import dedupe
from job_scout.companies.models import Company
from job_scout.companies.normalize import clean_url, domain_of
from job_scout.companies.size_filter import is_blocked, size_from_employees


def company(name, website, **kw):
    return Company(name=name, website=website, city="bengaluru", industry="software", **kw)


# ---------- normalisation ---------------------------------------------------------------
@pytest.mark.parametrize("raw", [
    "https://www.Nilenso.com/",
    "nilenso.com",
    "http://nilenso.com/about",
    "HTTPS://NILENSO.COM:443/careers?x=1",
    "  www.nilenso.com  ",
])
def test_every_spelling_of_a_website_gives_the_same_domain(raw):
    assert domain_of(clean_url(raw)) == "nilenso.com"


@pytest.mark.parametrize("raw", ["", "   ", "not a website", "localhost", "https://"])
def test_values_that_are_not_websites_are_rejected(raw):
    assert clean_url(raw) is None


def test_osm_double_values_keep_the_first_website():
    assert clean_url("a-company.com;other.com") == "https://a-company.com"


def test_subdomains_other_than_www_are_kept():
    # careers.foo.com is NOT foo.com's homepage; only "www." is treated as the same site.
    assert domain_of("https://careers.infosys.com/jobs") == "careers.infosys.com"


# ---------- deduplication ---------------------------------------------------------------
def test_dedupe_merges_the_same_company_from_two_sources():
    osm = company("Nilenso", "https://nilenso.com", sources=["osm"], description="short")
    llm = company("Nilenso Software LLP", "https://www.nilenso.com/", sources=["llm"],
                  description="a longer description", size="small")
    [merged] = dedupe([osm, llm])
    assert merged.name == "Nilenso"  # the earlier source wins on the name
    assert merged.description == "a longer description"  # the longer description is kept
    assert merged.size == "small"  # a known size fills a missing one
    assert merged.sources == ["llm", "osm"]  # both sources remembered


def test_dedupe_keeps_different_companies_apart_and_keeps_order():
    out = dedupe([company("A", "a.com"), company("B", "b.com"), company("A again", "https://www.a.com")])
    assert [c.domain for c in out] == ["a.com", "b.com"]


def test_dedupe_drops_records_without_a_domain():
    assert dedupe([company("No site", "not a url")]) == []


def test_blocklist_catches_subdomains_but_not_lookalikes():
    blocklist = ["infosys.com"]
    assert is_blocked(company("x", "https://careers.infosys.com"), blocklist)
    assert not is_blocked(company("x", "https://notinfosys.com"), blocklist)


def test_size_thresholds_are_decided_by_code():
    cfg = {"small_below": 200, "mid_below": 1000}
    assert [size_from_employees(n, cfg) for n in (None, 50, 200, 999, 1000)] == \
        ["unknown", "small", "mid", "mid", "large"]


# ---------- idempotent saves (in-memory SQLite: no file, no network) ----------------------
def test_saving_twice_updates_instead_of_duplicating():
    conn = db.connect(":memory:")
    c = company("Nilenso", "https://nilenso.com", sources=["osm"], size="mid")
    assert db.upsert_companies(conn, [c]) == (1, 0)
    assert db.upsert_companies(conn, [c]) == (0, 1)
    assert conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0] == 1


def test_a_later_unknown_size_does_not_wipe_a_real_estimate():
    conn = db.connect(":memory:")
    db.upsert_companies(conn, [company("Nilenso", "nilenso.com", size="mid", sources=["osm"])])
    db.upsert_companies(conn, [company("Nilenso", "nilenso.com", size="unknown", sources=["llm"],
                                       description=None)])
    row = db.get_company(conn, "nilenso.com")
    assert row["size"] == "mid"
    assert row["sources"] == "llm,osm"  # sources are a union over every run


def test_large_companies_are_stored_but_hidden_when_reading():
    conn = db.connect(":memory:")
    db.upsert_companies(conn, [company("Big", "big.com", size="large"), company("Small", "small.com", size="small")])
    shown = db.list_companies(conn, "bengaluru", "software", exclude_sizes=["large"])
    assert [r["domain"] for r in shown] == ["small.com"]
    assert db.get_company(conn, "big.com") is not None  # kept, so a later run can correct the label

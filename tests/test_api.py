"""Phase 5: the JSON API (job_scout/api.py), tested with FastAPI's TestClient.

TestClient sends requests straight into the app in the same process (no real server, no socket),
so these stay offline like every other test. Each test gets its own temporary SQLite file, and the
slow or paid steps (embedding-based ranking, the LLM drafter) are replaced with fakes.
"""

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from job_scout import api, config, db
from job_scout.companies.models import Company
from job_scout.drafts import cv as cvmod
from job_scout.drafts import rank as rankmod
from job_scout.drafts.context import Context

FAKE_CV = cvmod.CV(name="Tasha Test", links=["https://github.com/example"], strengths=["LLM pipelines"])
PROFILE = {"what_they_do": {"value": "Builds data tools", "source_url": "https://acme.io/about", "quote": "data"},
           "products": [], "clients": [], "tech_stack": [],
           "contacts": [{"kind": "email", "value": "hello@acme.io", "source_url": "https://acme.io/contact"},
                        {"kind": "email", "value": "ananya@hospital.com", "source_url": "https://acme.io/contact"}]}
BODY = "Hi Acme team,\n\nI saw that Acme builds data tools.\n\nWould you have room for an intern?"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))  # db.connect() reads this at call time
    monkeypatch.setattr(cvmod, "load", lambda: FAKE_CV)
    monkeypatch.setattr(cvmod, "CV_JSON", tmp_path / "cv.json")
    api._fits.update(key=None, scores={})  # the fit cache is module-level: start each test empty
    api._jobs.clear()

    conn = db.connect()
    db.upsert_companies(conn, [
        Company(name="Acme", website="https://acme.io", city="bengaluru", industry="software", size="small"),
        Company(name="Beta Labs", website="https://beta.dev", city="bengaluru", industry="software", size="mid"),
        Company(name="Gamma", website="https://gamma.in", city="bengaluru", industry="software", size="small"),
    ])
    db.save_profile(conn, "acme.io", True, [], json.dumps(PROFILE), kept=1, dropped=0)
    ctx = Context(domain="acme.io", name="Acme", website="https://acme.io", facts=[], chunks=[])
    checks = {"checks": [{"name": "specific", "passed": True, "reason": "names a real product", "by": "llm"}]}
    db.save_draft(conn, "acme.io", "Internship at Acme", BODY, json.dumps(checks), context_json=ctx.to_json())
    conn.close()

    # Ranking loads an embedding model: fake it with fixed scores (Gamma has no score: unknown fit).
    fits = [rankmod.Fit("beta.dev", "Beta Labs", "mid", "", 0.31, "LLM pipelines", False),
            rankmod.Fit("acme.io", "Acme", "small", "", 0.52, "LLM pipelines", True)]
    monkeypatch.setattr(rankmod, "rank", lambda conn, cv: (fits, []))
    return TestClient(api.app)


def wait_for(client, job_id, timeout=5.0):
    """Poll the job like the web page does, until it finishes."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in ("done", "error"):
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_companies_are_ranked_best_fit_first_with_their_stage(client):
    data = client.get("/api/companies", params={"city": " Bengaluru ", "industry": "software"}).json()
    assert [c["domain"] for c in data["companies"]] == ["acme.io", "beta.dev", "gamma.in"]  # unscored last
    assert [c["stage"] for c in data["companies"]] == ["drafted", "found", "found"]
    assert data["counts"] == {"found": 3, "researched": 1, "drafted": 1, "approved": 0}


def test_saved_searches_list_each_city_and_industry_with_progress(client):
    data = client.get("/api/searches").json()
    assert len(data) == 1
    assert {k: data[0][k] for k in ("city", "industry", "found", "researched", "drafted", "approved")} == {
        "city": "bengaluru", "industry": "software", "found": 3, "researched": 1, "drafted": 1, "approved": 0}


def test_unknown_company_is_a_404(client):
    assert client.get("/api/companies/nope.com").status_code == 404


def test_review_flags_emails_that_are_not_on_the_company_domain(client):
    data = client.get("/api/drafts/acme.io").json()
    assert data["emails"] == {"own": ["hello@acme.io"], "other": ["ananya@hospital.com"]}
    assert data["signature"].startswith("Best,\nTasha")


def test_saving_an_edit_reruns_code_checks_and_marks_llm_checks_stale(client):
    client.put("/api/drafts/acme.io/status", json={"status": "approved"})
    edit = {"subject": "Internship at Acme", "body": BODY + "\n\nThanks!"}
    data = client.put("/api/drafts/acme.io", json=edit).json()
    draft = data["draft"]
    assert draft["body"].endswith("Thanks!")
    assert draft["status"] == "draft"  # an approval was for the old text
    assert {c["by"] for c in draft["checks"]} == {"code", "llm"}
    llm_reason = next(c["reason"] for c in draft["checks"] if c["by"] == "llm")
    assert llm_reason.startswith("(stale")
    # Saving twice must not stack the stale note.
    again = client.put("/api/drafts/acme.io", json=edit).json()["draft"]
    assert next(c["reason"] for c in again["checks"] if c["by"] == "llm").count("stale") == 1


def test_only_draft_or_approved_are_valid_statuses(client):
    assert client.put("/api/drafts/acme.io/status", json={"status": "sent"}).status_code == 422
    assert client.put("/api/drafts/beta.dev/status", json={"status": "approved"}).status_code == 404
    data = client.put("/api/drafts/acme.io/status", json={"status": "approved"}).json()
    assert data["draft"]["status"] == "approved"


def test_drafting_needs_research_first(client):
    assert client.post("/api/drafts/beta.dev/generate").status_code == 409


def test_generate_runs_as_a_background_job_and_reports_its_log(client, monkeypatch):
    def fake_draft_one(conn, domain, cv, log=print):
        log("  attempt 1: 1/1 checks passed")
        db.save_draft(conn, domain, "New subject", "New body", json.dumps({"checks": []}))
        return None, []

    monkeypatch.setattr(api, "draft_one", fake_draft_one)
    resp = client.post("/api/drafts/acme.io/generate")
    assert resp.status_code == 202  # accepted: the work happens after the response
    job = wait_for(client, resp.json()["id"])
    assert job["state"] == "done" and job["log"] == ["  attempt 1: 1/1 checks passed"]
    assert set(job["cost"]) == {"seconds", "calls", "tokens_in", "tokens_out"}
    assert client.get("/api/drafts/acme.io").json()["draft"]["subject"] == "New subject"


def test_a_second_click_while_running_reuses_the_same_job(client, monkeypatch):
    release = threading.Event()

    def slow_draft_one(conn, domain, cv, log=print):
        release.wait(5)
        return None, []

    monkeypatch.setattr(api, "draft_one", slow_draft_one)
    first = client.post("/api/drafts/acme.io/generate").json()["id"]
    second = client.post("/api/drafts/acme.io/generate").json()["id"]
    release.set()
    assert first == second  # no double spend of the LLM quota
    wait_for(client, first)


def test_a_failing_job_reports_the_error_instead_of_crashing(client, monkeypatch):
    def broken(conn, domain, cv, log=print):
        raise RuntimeError("daily token limit reached")

    monkeypatch.setattr(api, "draft_one", broken)
    job = wait_for(client, client.post("/api/drafts/acme.io/generate").json()["id"])
    assert job["state"] == "error" and "daily token limit" in job["error"]

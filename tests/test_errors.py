"""Phase 4: error handling. Retries for temporary failures, clear reasons for permanent ones.

The network is faked: a FakeHttp object plays back a script of answers (an exception or a status code),
so we can test "times out once, then works" without a flaky real website.
"""

import pytest
import requests

from job_scout.companies import verify
from job_scout.research import crawl


def response(status=200, body=b"<html><title>Hi</title><body>Hello</body></html>", url="https://x.com/",
             headers=None):
    r = requests.Response()
    r.status_code, r._content, r.url = status, body, url
    r._content_consumed = True  # no real network stream behind it, so `with ... as r` has nothing to close
    r.headers.update({"Content-Type": "text/html; charset=utf-8", **(headers or {})})
    return r


class FakeHttp:
    """Plays back a list of answers, one per request. Counts the requests."""

    def __init__(self, *answers):
        self.answers, self.calls = list(answers), 0
        self.headers = {}

    def get(self, url, **kwargs):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setattr(crawl.time, "sleep", lambda s: None)  # no real waiting in tests
    monkeypatch.setattr(crawl.PoliteSession, "_load_robots", lambda self, url: None)
    return crawl.PoliteSession("https://x.com/")


def test_a_timeout_is_retried_once_then_succeeds(session):
    session.http = FakeHttp(requests.Timeout(), response())
    assert session.fetch_html("https://x.com/") is not None
    assert session.http.calls == 2


def test_a_server_that_stays_down_gives_up_with_a_reason(session):
    session.http = FakeHttp(requests.ConnectionError(), requests.ConnectionError())
    assert session.fetch_html("https://x.com/") is None
    assert "could not connect" in session.last_error
    assert session.http.calls == 2  # 1 try + 1 retry, not forever


def test_503_busy_is_retried(session):
    session.http = FakeHttp(response(503, headers={"Retry-After": "3"}), response())
    assert session.fetch_html("https://x.com/") is not None


def test_403_blocked_is_not_retried_and_says_blocked(session):
    session.http = FakeHttp(response(403))
    assert session.fetch_html("https://x.com/") is None
    assert session.http.calls == 1  # a firewall won't change its mind: don't hammer it
    assert "blocked" in session.last_error


def test_broken_certificate_is_not_retried(session):
    session.http = FakeHttp(requests.exceptions.SSLError("bad cert"))
    assert session.fetch_html("https://x.com/") is None
    assert session.http.calls == 1
    assert "certificate" in session.last_error


def test_crawl_reports_why_the_homepage_failed(monkeypatch):
    monkeypatch.setattr(crawl.time, "sleep", lambda s: None)
    monkeypatch.setattr(crawl.PoliteSession, "_load_robots", lambda self, url: None)
    fake = FakeHttp(requests.Timeout(), requests.Timeout())
    monkeypatch.setattr(crawl.requests, "Session", lambda: fake)
    result = crawl.crawl("https://x.com/")
    assert result.pages == []
    assert result.skipped == ["homepage did not load: timed out (site too slow or down)"]


# ---------- Phase 1 website check ----------------------------------------------------------
def test_verify_retries_a_timeout_and_keeps_the_final_url(monkeypatch):
    fake = FakeHttp(requests.Timeout(), response(200, url="https://x.io/"))
    monkeypatch.setattr(verify.requests, "get", fake.get)
    assert verify._final_url("https://x.com", 5, {}) == "https://x.io/"


def test_verify_counts_bot_blocking_as_alive_but_404_as_dead(monkeypatch):
    monkeypatch.setattr(verify.requests, "get", FakeHttp(response(403)).get)
    assert verify._final_url("https://x.com", 5, {}) == "https://x.com/"
    # 404 on https, then 404 on the http:// fallback: dead
    monkeypatch.setattr(verify.requests, "get", FakeHttp(response(404), response(404)).get)
    assert verify._final_url("https://x.com", 5, {}) is None


def test_verify_does_not_retry_a_missing_domain(monkeypatch):
    fake = FakeHttp(requests.ConnectionError(), requests.ConnectionError())  # https, then http fallback
    monkeypatch.setattr(verify.requests, "get", fake.get)
    assert verify._final_url("https://gone.example", 5, {}) is None
    assert fake.calls == 2  # one per scheme, no retries

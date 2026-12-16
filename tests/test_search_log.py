"""The web search: sources run at the same time, its log lines stay readable by the page, and a busy
map server falls back to an older saved answer. All offline: sources, website checks and sizes are faked."""

import json
import os
import re
import threading
import time

import pytest

from job_scout.companies import finder
from job_scout.companies.models import Company
from job_scout.companies.sources import osm
from job_scout.companies.sources.base import SourceError

# The same patterns web/components/SearchProgress.tsx looks for. If a log line changes, change both.
# (Since 16 Dec the page shows 3 plain steps, so it no longer reads the per-source lines.)
PAGE_PATTERNS = [
    r"(\d+) found -> (\d+) after dedupe",
    r"^Checking (\d+) websites",
    r"^-> (\d+) load \((\d+) dead",
    r"^Estimating company sizes",
]


def company(domain: str, source: str) -> Company:
    return Company(name=domain, website=f"https://{domain}", city="bengaluru", industry="software", sources=[source])


class FakeSource:
    """Waits until BOTH sources have started. Run one after the other, the first would wait forever
    (the timeout turns that into a failed test), so passing proves they run at the same time."""

    started = threading.Barrier(2, timeout=5)

    def __init__(self, name: str, domains: list[str]):
        self.name, self.domains = name, domains

    def find_companies(self, city, industry):
        self.started.wait()
        return [company(d, self.name) for d in self.domains]


@pytest.fixture
def fake_pipeline(monkeypatch):
    FakeSource.started.reset()
    sources = [FakeSource("osm", ["a.com", "b.com"]), FakeSource("llm", ["b.com", "c.com"])]
    monkeypatch.setattr(finder, "enabled_sources", lambda names: sources)
    monkeypatch.setattr(finder.verify, "keep_live", lambda cs: (cs[:-1], cs[-1:], []))  # last one "dead"
    monkeypatch.setattr(finder, "estimate_sizes", lambda cs: [c.model_copy(update={"size": "small"}) for c in cs])


def test_sources_run_at_the_same_time_and_keep_config_order(fake_pipeline):
    log: list[str] = []
    found = finder.find_companies("bengaluru", "software", log=log.append)
    assert [c.domain for c in found] == ["a.com", "b.com"]  # c.com was the "dead" one
    b = next(c for c in found if c.domain == "b.com")
    assert b.sources == ["llm", "osm"]  # merged from both


def test_log_lines_match_what_the_page_reads(fake_pipeline):
    log: list[str] = []
    finder.find_companies("bengaluru", "software", log=log.append)
    lines = [line.strip() for line in log]
    for pattern in PAGE_PATTERNS:
        assert any(re.search(pattern, line) for line in lines), f"no log line for the page step {pattern!r}"


def test_busy_map_servers_fall_back_to_an_older_saved_answer(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(osm, "CACHE_DIR", tmp_path)
    source = osm.OsmSource()
    query = "[out:json]; fake query"
    cache_file = tmp_path / f"overpass-{__import__('hashlib').sha256(query.encode()).hexdigest()[:16]}.json"
    cache_file.write_text(json.dumps([{"tags": {"name": "Old Co"}}]))
    month_ago = time.time() - 30 * 86_400
    os.utime(cache_file, (month_ago, month_ago))  # older than cache_days: normally ignored

    def all_busy(q):
        raise SourceError("all Overpass servers failed")

    monkeypatch.setattr(source, "_overpass_live", all_busy)
    assert source._overpass(query) == [{"tags": {"name": "Old Co"}}]
    assert "[osm] using cached answer from 30 days ago" in capsys.readouterr().out


def test_busy_map_servers_with_no_saved_answer_still_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(osm, "CACHE_DIR", tmp_path)
    source = osm.OsmSource()
    monkeypatch.setattr(source, "_overpass_live", lambda q: (_ for _ in ()).throw(SourceError("busy")))
    with pytest.raises(SourceError):
        source._overpass("another query")


def test_a_dropped_connection_while_sizing_keeps_the_companies(monkeypatch):
    """Bug from her real search (16 Dec): the Wi-Fi dropped during the LAST step (size estimate), the
    openai library raised APIConnectionError, nothing caught it, and the whole search failed unsaved after
    11 minutes. Sizing is optional, so a network error now just leaves the size "unknown"."""
    import httpx
    import openai

    from job_scout.companies import size_filter

    def offline(*args, **kwargs):
        raise openai.APIConnectionError(request=httpx.Request("POST", "http://llm.invalid/v1/chat/completions"))

    monkeypatch.setattr(size_filter.llm, "ask_json", offline)
    sized = size_filter.estimate_sizes([company("a.com", "osm"), company("b.com", "llm")])
    assert [(c.domain, c.size) for c in sized] == [("a.com", "unknown"), ("b.com", "unknown")]

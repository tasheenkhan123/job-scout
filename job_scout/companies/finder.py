"""The pipeline: every source -> one clean, de-duplicated list of small/mid companies.

    sources ─▶ dedupe ─▶ blocklist ─▶ verify websites ─▶ dedupe again ─▶ blocklist ─▶ size ─▶ keep small/mid

Cheap steps run before expensive ones: dedupe and blocklist first, so we don't make
network checks or LLM calls for companies we'd throw away anyway.

The sources run AT THE SAME TIME (one thread each): OpenStreetMap mostly waits on busy map servers and the
LLM mostly waits on Groq, so while one waits the other works. Total = the slower source, not the sum.

The log lines below are read by the web page (web/components/SearchProgress.tsx) to tick off its steps;
tests/test_search_log.py pins them, so change both together.
"""

from concurrent.futures import ThreadPoolExecutor

from job_scout.companies import settings, verify
from job_scout.companies.models import Company
from job_scout.companies.size_filter import estimate_sizes, is_blocked
from job_scout.companies.sources import SourceError, enabled_sources


def merge(a: Company, b: Company) -> Company:
    """Two records for the same domain -> one. `a` came first (earlier source in sources.toml)."""
    longer_description = max([a.description or "", b.description or ""], key=len) or None
    return a.model_copy(
        update={
            "description": longer_description,
            "size": a.size or b.size,
            "sources": sorted(set(a.sources) | set(b.sources)),
        }
    )


def dedupe(companies: list[Company]) -> list[Company]:
    """One company per web domain. A dict lookup per company: O(n), not comparing every pair (O(n²))."""
    by_domain: dict[str, Company] = {}
    for c in companies:
        if not c.domain:
            continue
        by_domain[c.domain] = merge(by_domain[c.domain], c) if c.domain in by_domain else c
    return list(by_domain.values())


def _ask(source, city: str, industry: str, log) -> list[Company]:
    """One source, start to finish. Runs in its own thread."""
    log(f"Asking {source.name}...")
    try:
        results = source.find_companies(city, industry)
    except SourceError as e:
        log(f"  [{source.name}] skipped: {e}")  # one broken source doesn't stop the others
        return []
    log(f"  [{source.name}] {len(results)} companies with a website")
    return results


def find_companies(city: str, industry: str, log=print) -> list[Company]:
    cfg = settings.load()
    blocklist = cfg["filter"]["blocklist"]

    sources = enabled_sources(cfg["enabled"])
    with ThreadPoolExecutor(max_workers=max(1, len(sources)), thread_name_prefix="source") as pool:
        futures = [pool.submit(_ask, s, city, industry, log) for s in sources]
    # Read the results in CONFIG order, not finishing order: earlier sources win in merge(), as before.
    found: list[Company] = [c for f in futures for c in f.result()]

    unique = dedupe(found)
    log(f"\n{len(found)} found -> {len(unique)} after dedupe")

    unique = [c for c in unique if not is_blocked(c, blocklist)]
    log(f"-> {len(unique)} after blocklist")

    log(f"Checking {len(unique)} websites...")
    alive, dead, moved = verify.keep_live(unique)
    log(f"-> {len(alive)} load ({len(dead)} dead: {', '.join(c.domain for c in dead) or 'none'})")
    if moved:
        log(f"   {len(moved)} redirect to a different domain. Check these by hand (rebrand, or hijacked domain?):")
        for line in moved:
            log(f"     {line}")

    alive = [c for c in dedupe(alive) if not is_blocked(c, blocklist)]  # redirects can merge/park domains
    log(f"-> {len(alive)} after re-dedupe on final URLs")

    log("Estimating company sizes...")
    sized = estimate_sizes(alive)
    big = [c.name for c in sized if c.size in cfg["filter"]["drop_sizes"]]
    log(f"-> {len(sized) - len(big)} small/mid/unknown, {len(big)} large ({', '.join(big) or 'none'})")
    # Return ALL verified companies with their size. The "no large companies" rule is applied
    # when reading (db.list_companies), so a later run can correct a wrong size label.
    return sized

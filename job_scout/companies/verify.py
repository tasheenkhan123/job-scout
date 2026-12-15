"""Check that each company's website really loads. Catches LLM-invented domains and dead OSM entries.

Rules:
  - any real HTTP answer counts as "alive", including 401/403/429: the server exists, it just
    doesn't like bots. Only DNS failures, connection errors, timeouts and 5xx/404/410 count as dead.
  - redirects are followed, and we keep the FINAL URL: if juspay.in redirects to juspay.io, the
    company's real domain is juspay.io (this also helps dedupe).
Limitation: a parked "this domain is for sale" page loads fine. The blocklist catches the
common parking hosts that we get redirected to; others slip through.
"""

from concurrent.futures import ThreadPoolExecutor

import requests

from job_scout.companies import settings
from job_scout.companies.models import Company

DEAD_STATUSES = {404, 410}


def _final_url(url: str, timeout: int, headers: dict) -> str | None:
    """Return where the site ends up, or None if it doesn't load."""
    candidates = [url]
    if url.startswith("https://"):
        candidates.append("http://" + url.removeprefix("https://"))  # some small sites have no https
    for candidate in candidates:
        for attempt in range(2):  # Phase 4: one retry after a TIMEOUT only (a slow site isn't a dead site)
            try:
                # stream=True: we only need the status and final URL, not the page body.
                with requests.get(candidate, timeout=timeout, headers=headers, allow_redirects=True, stream=True) as r:
                    if r.status_code < 500 and r.status_code not in DEAD_STATUSES:
                        return r.url
                    break  # a real "dead" answer (404, 5xx): don't retry, try the http:// version
            except requests.Timeout:
                continue  # one more try; DNS / connection errors below are not retried (domain gone)
            except requests.RequestException:
                break
    return None


def keep_live(companies: list[Company]) -> tuple[list[Company], list[Company], list[str]]:
    """Split companies into (alive, dead). Alive ones get their website set to the final URL.

    Also returns 'moved': companies whose site redirected to a DIFFERENT domain. Often fine
    (acquisition, rebrand), sometimes an expired domain now owned by a spammer. Flag, don't guess.
    """
    cfg = settings.load()
    headers = {"User-Agent": cfg["user_agent"]}
    timeout = cfg["verify"]["timeout_seconds"]

    def check(c: Company) -> str | None:
        return _final_url(c.website, timeout, headers)

    # Threads: each check mostly WAITS on the network, so 16 at once is ~16x faster.
    with ThreadPoolExecutor(max_workers=cfg["verify"]["parallel_checks"]) as pool:
        results = list(pool.map(check, companies))  # map keeps the input order

    alive, dead, moved = [], [], []
    for company, final in zip(companies, results):
        if final:
            updated = company.model_copy(update={"website": final})
            if updated.domain != company.domain:
                moved.append(f"{company.name}: {company.domain} -> {updated.domain}")
            alive.append(updated)
        else:
            dead.append(company)
    return alive, dead, moved

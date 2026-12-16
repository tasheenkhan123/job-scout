"""Time the website-check step (verify.keep_live) on companies already saved. Free: no LLM calls.

    python scripts/time_verify.py [parallel_checks ...]

Reads the database read-only. Prints the wall time for each parallel setting, and the slowest sites,
so we can see whether a few slow sites (timeouts) or the number of waves decides the total.
"""

import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from job_scout import config
from job_scout.companies import settings, verify
from job_scout.companies.models import Company

conn = sqlite3.connect(f"file:{config.DB_PATH}?mode=ro", uri=True)
rows = conn.execute("SELECT name, website, city, industry FROM companies WHERE city='bengaluru' AND industry='software'").fetchall()
companies = [Company(name=n, website=w, city=c, industry=i, sources=["osm"]) for n, w, c, i in rows]
cfg = settings.load()
headers, timeout = {"User-Agent": cfg["user_agent"]}, cfg["verify"]["timeout_seconds"]
print(f"{len(companies)} saved sites, timeout {timeout}s")


def timed(c):
    t = time.monotonic()
    ok = verify._final_url(c.website, timeout, headers)
    return time.monotonic() - t, c.domain, bool(ok)


for workers in [int(x) for x in sys.argv[1:]] or [cfg["verify"]["parallel_checks"]]:
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        per_site = list(pool.map(timed, companies))
    total = time.monotonic() - t0
    per_site.sort(reverse=True)
    ok = sum(o for _, _, o in per_site)
    print(f"\nparallel={workers}: {total:.1f}s total, {ok} load, {len(companies) - ok} dead")
    print("  slowest:", ", ".join(f"{d} {s:.0f}s{'' if o else ' (dead)'}" for s, d, o in per_site[:6]))
    print(f"  median site {per_site[len(per_site) // 2][0]:.1f}s")

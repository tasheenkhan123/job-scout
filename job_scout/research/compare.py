"""Phase 2b experiment: the 2a pipeline vs the 2b agent on the same companies.

    python -m job_scout.research.compare                  # the 8 test companies
    python -m job_scout.research.compare exotel.com --redo

For each company, run both and measure the same things with the same code:
LLM calls + tokens (llm.usage), wall time, pages read, facts kept/dropped by ground(),
and which facts only one side found. Results are saved after EVERY company to
data/compare/results.json, so a crash or the daily limit doesn't lose earlier work
(re-running skips companies already done, unless --redo).

Before each run we wait until the rate-limit window is empty, so neither side pays for
the other's tokens in its timing.
"""

import argparse
import json
import re
import time
from pathlib import Path

from job_scout import db, llm
from job_scout.research.__main__ import research_one, research_with_agent
from job_scout.research.profile import FACT_LISTS

TEST_COMPANIES = ["nilenso.com", "canvasjs.com", "exotel.com", "codemancers.com", "reckonsys.com",
                  "hasura.io", "zetaglobal.com", "dewi1001.com"]
OUT = Path("data/compare/results.json")


def measured(fn, *args) -> dict:
    """Run fn, and add what it cost: LLM calls, tokens, seconds."""
    llm.wait_until_idle()
    calls, tokens, t0 = llm.usage.calls, llm.usage.tokens, time.monotonic()
    try:
        result = fn(*args)
    except Exception as e:  # reliability is one of the things we measure: record, don't crash
        result = {"pages": [], "site_ok": False, "kept": 0, "dropped": [], "profile": None,
                  "errors": [f"crashed: {type(e).__name__}: {e}"]}
    profile = result.pop("profile", None)
    return result | {
        "calls": llm.usage.calls - calls,
        "tokens": llm.usage.tokens - tokens,
        "seconds": round(time.monotonic() - t0),
        "facts": _facts(profile),
        "dropped": [str(d) for d in result.get("dropped", [])],
    }


def _facts(profile) -> dict[str, list[str]]:
    if profile is None:
        return {}
    facts = {f: [x.value for x in getattr(profile, f)] for f in FACT_LISTS}
    facts["what_they_do"] = [profile.what_they_do.value] if profile.what_they_do else []
    return facts


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def overlap(a: dict, b: dict) -> tuple[int, int, int]:
    """(found by both, only by a, only by b). Rough: two facts 'match' if one's letters
    contain the other's ("Swiggy" ~ "Swiggy (food delivery)"). what_they_do is skipped
    (it's one sentence each, phrased differently every time)."""
    both = only_a = only_b = 0
    for field in FACT_LISTS:
        ka, kb = [_key(v) for v in a.get(field, [])], [_key(v) for v in b.get(field, [])]
        match = lambda x, others: any(x and o and (x in o or o in x) for o in others)  # noqa: E731
        both += sum(match(x, kb) for x in ka)
        only_a += sum(not match(x, kb) for x in ka)
        only_b += sum(not match(x, ka) for x in kb)
    return both, only_a, only_b


def table(results: dict) -> str:
    rows = ["| Company | Pages 2a / 2b | LLM calls | Tokens | Time (s) | Facts kept | Dropped | Same / only 2a / only 2b | Agent stop |",
            "|---|---|---|---|---|---|---|---|---|"]
    tot = {"calls": [0, 0], "tokens": [0, 0], "seconds": [0, 0], "kept": [0, 0], "dropped": [0, 0]}
    for domain, r in results.items():
        p, a = r["pipeline"], r["agent"]
        for k in tot:
            for i, side in enumerate((p, a)):
                tot[k][i] += len(side[k]) if k == "dropped" else side[k]
        both, only_p, only_a = overlap(p["facts"], a["facts"])
        rows.append(f"| {domain} | {len(p['pages'])} / {len(a['pages'])} | {p['calls']} / {a['calls']} | "
                    f"{p['tokens']:,} / {a['tokens']:,} | {p['seconds']} / {a['seconds']} | {p['kept']} / {a['kept']} | "
                    f"{len(p['dropped'])} / {len(a['dropped'])} | {both} / {only_p} / {only_a} | {a.get('stop_reason', '')[:40]} |")
    rows.append(f"| **Total** | | **{tot['calls'][0]} / {tot['calls'][1]}** | **{tot['tokens'][0]:,} / {tot['tokens'][1]:,}** | "
                f"**{tot['seconds'][0]} / {tot['seconds'][1]}** | **{tot['kept'][0]} / {tot['kept'][1]}** | "
                f"**{tot['dropped'][0]} / {tot['dropped'][1]}** | | |")
    return "\n".join(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare the 2a pipeline with the 2b agent.")
    parser.add_argument("domains", nargs="*", default=TEST_COMPANIES)
    parser.add_argument("--redo", action="store_true", help="re-run companies already in the results file")
    parser.add_argument("--side", choices=["both", "pipeline", "agent"], default="both",
                        help="with --redo: re-run only one side, keep the other's saved result")
    args = parser.parse_args()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    results = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    conn = db.connect()
    for domain in args.domains:
        if domain in results and not args.redo:
            print(f"(skipping {domain}: already in {OUT})")
            continue
        company = db.get_company(conn, domain)
        if company is None:
            print(f"unknown domain: {domain}")
            continue
        entry = results.get(domain, {})
        if args.side in ("both", "pipeline") or "pipeline" not in entry:
            entry["pipeline"] = measured(research_one, conn, company)
        if args.side in ("both", "agent") or "agent" not in entry:
            entry["agent"] = measured(research_with_agent, company)
        results[domain] = entry
        OUT.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n" + table(results))
    OUT.with_suffix(".md").write_text(table(results) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

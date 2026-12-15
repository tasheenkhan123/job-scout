"""Command: research companies from Phase 1 and build their profiles + knowledge base.

    python -m job_scout.research nilenso.com              # one or more companies, by domain
    python -m job_scout.research --all bengaluru software # every small/mid company there
    python -m job_scout.research --all bengaluru software --limit 5 --skip-done
    python -m job_scout.research --search "data engineering" [--domain x.com]
    python -m job_scout.research --agent nilenso.com      # Phase 2b: the LLM picks the pages (nothing saved)

Pipeline per company (fixed order, no LLM deciding anything; the agent version is agent.py):
    crawl -> save pages -> site check -> [LLM profile -> grounding] -> save profile -> embed chunks
"""

import argparse
import sys
import time

import openai

from job_scout import db, llm
from job_scout.companies import settings
from job_scout.research import agent, knowledge
from job_scout.research.crawl import crawl
from job_scout.research.profile import count_facts, extract_profile
from job_scout.research.site_check import check_site


def research_one(conn, company) -> dict:
    """The 2a pipeline for one company. Returns a small summary (used by compare.py)."""
    domain, name = company["domain"], company["name"]
    print(f"\n=== {name} ({domain}) ===")
    t0 = time.monotonic()

    result = crawl(company["website"])
    print(f"  crawled {len(result.pages)} pages: " + ", ".join(p.page_type for p in result.pages))
    for reason in result.skipped:
        print(f"  skipped: {reason}")
    db.save_pages(conn, domain, result.pages)

    summary = {"pages": [p.url for p in result.pages], "site_ok": False, "flags": [], "kept": 0,
               "dropped": [], "profile": None, "errors": []}
    check = check_site(name, company["website"], result.pages)
    if check.blocked:
        print(f"  NOT a usable company site: {'; '.join(check.flags)} (no LLM call spent)")
        db.save_profile(conn, domain, False, check.flags, None, 0, 0)
        return summary | {"flags": check.flags}

    try:
        profile, dropped = extract_profile(dict(company), result.pages)
    except llm.DailyLimit:
        raise  # not this company's fault: don't save it as "failed", let the caller stop the batch
    # bad JSON, cut-off reply, daily limit... and openai.BadRequestError: Groq answers 400
    # "Failed to generate JSON" when the MODEL's output breaks JSON mode (found in Phase 2b).
    except (ValueError, RuntimeError, openai.BadRequestError) as e:
        print(f"  LLM step failed: {e}")
        db.save_profile(conn, domain, False, check.flags + [f"extraction failed: {e}"], None, 0, 0)
        return summary | {"flags": check.flags, "errors": [f"extraction failed: {e}"]}

    flags = list(check.flags)
    if not profile.site_match.matches_company:
        flags.append(f"LLM: site doesn't match the company: {profile.site_match.reason}")
    # Both must agree: the cheap code check found the name AND the LLM judged it the same company.
    site_ok = check.name_found and profile.site_match.matches_company

    kept = count_facts(profile)
    db.save_profile(conn, domain, site_ok, flags, profile.model_dump_json(), kept, len(dropped))

    chunks = knowledge.index_company(domain, name, result.pages) if site_ok else 0
    if not site_ok:
        knowledge.collection().delete(where={"domain": domain})  # don't keep a wrong site's text

    print(f"  site ok: {site_ok}" + (f"  flags: {'; '.join(flags)}" if flags else ""))
    print(f"  facts kept: {kept}, dropped by grounding check: {len(dropped)}")
    for reason in dropped:
        print(f"    - dropped: {reason}")
    print(f"  chunks embedded: {chunks}   ({time.monotonic() - t0:.0f}s)")
    print_profile(profile)
    return summary | {"site_ok": site_ok, "flags": flags, "kept": kept, "dropped": dropped, "profile": profile}


def research_with_agent(company) -> dict:
    """Phase 2b: the agent chooses the pages. Prints the result; saves nothing to SQLite."""
    print(f"\n=== {company['name']} ({company['domain']}) [agent] ===")
    result = agent.research(dict(company))
    print(f"  pages read: {len(result['pages'])}, LLM steps: {result['steps']}, stopped: {result['stop_reason']}")
    for e in result["errors"]:
        print(f"  error: {e}")
    print(f"  site ok: {result['site_ok']}" + (f"  flags: {'; '.join(result['flags'])}" if result["flags"] else ""))
    print(f"  facts kept: {result['kept']}, dropped by grounding check: {len(result['dropped'])}")
    for reason in result["dropped"]:
        print(f"    - dropped: {reason}")
    print(f"  ({result['seconds']}s)")
    if result["profile"]:
        print_profile(result["profile"])
    return result


def print_profile(profile) -> None:
    def line(label, fact):
        print(f"    {label:9} {fact.value}\n              <- {fact.source_url}  \"{fact.quote[:70]}\"")

    if profile.what_they_do:
        line("what:", profile.what_they_do)
    for field in ("products", "clients", "tech_stack", "contacts"):
        for fact in getattr(profile, field):
            line(field[:8] + ":", fact)


def main() -> None:
    parser = argparse.ArgumentParser(description="Research companies: crawl, profile, embed.")
    parser.add_argument("domains", nargs="*", help="company domains, e.g. nilenso.com")
    parser.add_argument("--all", nargs=2, metavar=("CITY", "INDUSTRY"), help="all small/mid companies for a search")
    parser.add_argument("--limit", type=int, help="stop after N companies")
    parser.add_argument("--skip-done", action="store_true", help="skip companies that already have a profile")
    parser.add_argument("--search", help="search the knowledge base instead of researching")
    parser.add_argument("--domain", help="with --search: only this company")
    parser.add_argument("--agent", action="store_true", help="Phase 2b: let the LLM choose the pages (saves nothing)")
    args = parser.parse_args()

    if args.search:
        for hit in knowledge.search(args.search, domain=args.domain):
            print(f"[{hit['distance']}] {hit['url']}\n    {hit['text'][:200]!r}")
        return

    conn = db.connect()
    if args.all:
        city, industry = (s.lower() for s in args.all)
        companies = db.list_companies(conn, city, industry, exclude_sizes=settings.load()["filter"]["drop_sizes"])
    else:
        companies = [c for d in args.domains if (c := db.get_company(conn, d)) or print(f"unknown domain: {d}")]
    if args.skip_done:
        done = db.researched_domains(conn)
        companies = [c for c in companies if c["domain"] not in done]
    if args.limit:
        companies = companies[: args.limit]
    if not companies:
        sys.exit("Nothing to research.")

    failed = []
    for company in companies:
        # Phase 4: one company crashing (a weird page, a Chroma error) must not stop a 50-company batch.
        # Known failures are handled inside research_one; this catches the UNknown ones and moves on.
        try:
            research_with_agent(company) if args.agent else research_one(conn, company)
        except llm.DailyLimit as e:
            print(f"\nStopping: {e}")
            break
        except Exception as e:  # noqa: BLE001 (deliberately broad: log it, keep going)
            print(f"  FAILED, skipping: {type(e).__name__}: {e}")
            failed.append(company["domain"])
    if failed:
        print(f"\n{len(failed)} failed (re-run them later): {' '.join(failed)}")


if __name__ == "__main__":
    main()

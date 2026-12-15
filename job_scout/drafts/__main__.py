"""Command: the email drafter.

    python -m job_scout.drafts cv <path-to-cv.pdf>     # parse the CV once -> data/cv.json
    python -m job_scout.drafts draft nilenso.com ...   # draft (or redraft) emails for these companies
    python -m job_scout.drafts draft --all             # every company with a usable profile
    python -m job_scout.drafts list                    # companies + draft status
    python -m job_scout.drafts rank                    # free fit ranking of ALL companies vs her strengths
Review, edit and approve on the review screen:  streamlit run job_scout/review_app.py
"""

import argparse

import openai

from job_scout import db, llm
from job_scout.drafts import cv as cvmod
from job_scout.drafts import rank
from job_scout.drafts.drafter import draft_one


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m job_scout.drafts")
    sub = parser.add_subparsers(dest="command", required=True)
    p_cv = sub.add_parser("cv", help="parse the CV into data/cv.json")
    p_cv.add_argument("path")
    p_draft = sub.add_parser("draft", help="draft emails")
    p_draft.add_argument("domains", nargs="*")
    p_draft.add_argument("--all", action="store_true", help="every company with a usable profile")
    sub.add_parser("list", help="companies with profiles, and their draft status")
    p_rank = sub.add_parser("rank", help="fit ranking vs her CV strengths (free, local embeddings)")
    p_rank.add_argument("--top", type=int, default=30)
    args = parser.parse_args()

    if args.command == "cv":
        text = cvmod.read_text(args.path)
        cv = cvmod.parse(text)
        for warning in cvmod.check(cv, text):
            print("  warning:", warning)
        cvmod.save(cv)
        print(f"Saved {cvmod.CV_JSON}: {len(cv.skills)} skills, {len(cv.projects)} projects")
        print("Strengths:", *cv.strengths, sep="\n  - ")
        return

    conn = db.connect()
    if args.command == "list":
        for r in db.list_draftable(conn):
            print(f"{r['domain']:<22} {r['name']:<40} facts={r['facts_kept']:<3} {r['status'] or '-'}")
        return

    cv = cvmod.load()
    if args.command == "rank":
        rank.show(*rank.rank(conn, cv), top=args.top)
        return

    domains = [r["domain"] for r in db.list_draftable(conn)] if args.all else args.domains
    for domain in domains:
        print(f"\n=== {domain} ===")
        try:
            draft, _ = draft_one(conn, domain, cv)
        except llm.DailyLimit as e:  # the quota is gone for every company, not just this one: stop
            print(f"  STOPPED: {e}\n  Not drafted yet: {' '.join(domains[domains.index(domain):])}")
            break
        except (ValueError, RuntimeError, openai.BadRequestError) as e:  # bad JSON, cut-off reply, Groq 400
            print(f"  FAILED: {e}")
            continue
        print(f"\nSubject: {draft.subject}\n\n{draft.body}")


if __name__ == "__main__":
    main()

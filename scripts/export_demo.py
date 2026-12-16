"""Save a read-only snapshot of the API for the public demo (Vercel), with nothing personal in it.

    python scripts/export_demo.py        (inside WSL, from the project folder)
    -> web/demo-data/demo.json           (commit it; the web app reads it when NEXT_PUBLIC_DEMO=1)

WHY A SNAPSHOT: the real backend needs ~1 GB of memory (MiniLM + torch) and an LLM key, so it can't run
for free in public. The pages only READ data, so we record the API's own answers once and serve those.
It asks the API the same questions the pages ask (FastAPI's TestClient: no server needed, same code path),
so the shapes can never drift from what the frontend expects.

FREE AND OFFLINE: only GET endpoints, which read the database and rank with local embeddings. No LLM.

PRIVACY, CHECKED BY CODE (not by eye):
  - no drafts at all (the letters are hers and quote her CV)
  - "matched" (the CV phrase a company sits closest to) is blanked: it comes from her CV
  - company contact addresses are dropped (they can be people's own inboxes)
  - finally, every string from the CV that could identify her (name, email, links, project names,
    schools) is searched for in the whole file; if one is found, the script stops and writes nothing.
"""

import json
import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so `job_scout` imports from the repo

from job_scout.api import app  # noqa: E402

OUT = Path("web/demo-data/demo.json")
CV = Path("data/cv.json")


def strip_company(row: dict) -> dict:
    row = {**row, "matched": ""}
    return row


def strip_profile(profile: dict | None) -> dict | None:
    if not profile:
        return profile
    return {k: v for k, v in profile.items() if k != "contacts"}


def strings(x) -> list[str]:
    """Every string inside a JSON-like value (dicts, lists, nested)."""
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in x.values() for s in strings(v)]
    if isinstance(x, list):
        return [s for v in x for s in strings(v)]
    return []


def private_words() -> list[str]:
    """What must never appear in the demo: the CV's identifying bits. Job Scout itself is allowed."""
    cv = json.loads(CV.read_text())
    words = [cv.get("name", ""), cv.get("email", "")]
    words += cv.get("name", "").split()  # first and last name on their own
    for link in cv.get("links", []):
        words.append(link)
        words += [p for p in re.split(r"[/:@.?=]", link) if len(p) >= 5 and p not in {"https", "github", "linkedin", "www"}]
    words += [p.get("name", "") for p in cv.get("projects", [])]
    words += strings(cv.get("education", []))
    words += cv.get("strengths", [])  # the "matched" phrases come from here
    allowed = {"job scout"}
    return sorted({w.strip().lower() for w in words if len(w.strip()) >= 4 and w.strip().lower() not in allowed})


def main() -> None:
    api = TestClient(app)

    def get(path: str):
        res = api.get(path)
        res.raise_for_status()
        return res.json()

    searches = get("/api/searches")
    demo = {"searches": searches, "skills": get("/api/skills"), "next_up": get("/api/next-up?limit=3"),
            "lists": {}, "companies": {}}

    for s in searches:
        lst = get(f"/api/companies?city={s['city']}&industry={s['industry']}")
        lst["companies"] = [strip_company(c) for c in lst["companies"]]
        demo["lists"][f"{s['city']}|{s['industry']}"] = lst
        for c in lst["companies"]:
            d = get(f"/api/companies/{c['domain']}")
            d["matched"] = ""
            if d["research"]:
                d["research"]["profile"] = strip_profile(d["research"]["profile"])
            demo["companies"][c["domain"]] = d

    text = json.dumps(demo, ensure_ascii=False, separators=(",", ":"))
    low = text.lower()
    leaks = [w for w in private_words() if w in low]
    if leaks:
        # Show where, not what: the words themselves are the private part.
        where = sorted({k for k in ("lists", "companies", "next_up", "skills", "searches")
                        if any(w in json.dumps(demo[k], ensure_ascii=False).lower() for w in leaks)})
        sys.exit(f"STOPPED, nothing written: {len(leaks)} private word(s) found in: {', '.join(where)}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUT}: {len(searches)} searches, {len(demo['companies'])} companies, "
          f"{len(text) // 1024} KB. Privacy check passed ({len(private_words())} private words searched).")


if __name__ == "__main__":
    main()

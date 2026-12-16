"""Phase 5: a small JSON API over the existing pipeline, for the Next.js frontend in web/.

    python -m job_scout.api          (inside WSL, from the project folder; serves http://127.0.0.1:8000)
    http://127.0.0.1:8000/docs       FastAPI's free, auto-generated page to try every endpoint

Like the Streamlit pages, this file only CALLS existing functions; it holds no pipeline logic:
    search   -> companies.finder.find_companies + db.upsert_companies   (Phase 1)
    rank     -> drafts.rank.rank                                         (Phase 3, local embeddings, free)
    research -> research.__main__.research_one                           (Phase 2a)
    draft    -> drafts.drafter.draft_one, drafts.judge                   (Phase 3)

REST shape: URLs name THINGS (companies, drafts, jobs), HTTP verbs say what happens to them:
    GET  /api/companies?city=&industry=      the ranked list + counts
    GET  /api/companies/{domain}             one company's dossier (profile facts, status)
    POST /api/companies/{domain}/research    start a research job            -> 202 + job
    POST /api/searches                       start a new search job          -> 202 + job
    GET  /api/drafts/{domain}                everything the review screen needs
    PUT  /api/drafts/{domain}                save her edit (code checks re-run, LLM checks marked stale)
    PUT  /api/drafts/{domain}/status         approve / unapprove
    POST /api/drafts/{domain}/generate       write (or rewrite) the draft    -> 202 + job
    POST /api/drafts/{domain}/recheck        ask the LLM judge again         -> 202 + job
    GET  /api/jobs, /api/jobs/{id}           poll a job: state, live log, time + token cost

LONG STEPS ARE BACKGROUND JOBS. Research takes ~20 s, drafting 1-3 min, a search several minutes.
Holding one HTTP request open that long hits proxy timeouts and shows nothing until the end, so a
POST answers at once (202 Accepted + a job id) and the page polls GET /api/jobs/{id} every second,
showing the log as it grows. Shortcut: jobs live in memory, so restarting the server forgets them.
A real multi-user app would use a queue (Celery / RQ + Redis) or a jobs table in the database.
"""

import contextlib
import io
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from job_scout import db, llm
from job_scout import skills as skillsmod
from job_scout.companies import settings
from job_scout.companies.finder import find_companies
from job_scout.drafts import cv as cvmod
from job_scout.drafts import judge
from job_scout.drafts import rank as rankmod
from job_scout.drafts.context import Context
from job_scout.drafts.drafter import checks_to_json, draft_one
from job_scout.drafts.writer import Draft, signature
from job_scout.research.__main__ import research_one

app = FastAPI(title="Job Scout API", version="5.0")


# ---------- One SQLite connection per request ------------------------------------------------
def get_conn():
    """FastAPI DEPENDENCY: every endpoint that lists `conn = Depends(get_conn)` gets a fresh
    connection, closed after the response (the code after `yield`). Cheap for SQLite, and no
    connection is ever shared between two requests running at the same time."""
    conn = db.connect(check_same_thread=False)  # opened and used in different worker threads
    try:
        yield conn
    finally:
        conn.close()


def _company_or_404(conn, domain: str):
    company = db.get_company(conn, domain)
    if company is None:
        raise HTTPException(404, f"No saved company with the domain {domain}.")
    return company


def _usable_profile_or_409(conn, domain: str) -> dict:
    row = conn.execute("SELECT site_ok, profile_json FROM profiles WHERE domain = ?", (domain,)).fetchone()
    if not row or not row["site_ok"] or not row["profile_json"]:
        raise HTTPException(409, "This company has no usable research yet. Research it first.")
    return json.loads(row["profile_json"])


def _load_cv():
    try:
        return cvmod.load()
    except FileNotFoundError:
        raise HTTPException(409, "No parsed CV yet. Run: python -m job_scout.drafts cv <your CV.pdf>") from None


# ---------- Fit scores (free, local embeddings), cached -----------------------------------------
_fits: dict = {"key": None, "scores": {}}
_fits_lock = threading.Lock()  # two requests arriving together compute it once, not twice


def _data_key(conn) -> tuple:
    """Changes whenever the company data changes: a company is researched or a search adds companies.
    Both embedding caches (CV fit, skills) are thrown away when it changes."""
    p = conn.execute("SELECT COUNT(*) n, MAX(researched_at) t FROM profiles").fetchone()
    c = conn.execute("SELECT COUNT(*) n, MAX(last_seen) t FROM companies").fetchone()
    return (p["n"], p["t"], c["n"], c["t"])


def fit_scores(conn) -> dict[str, tuple[float, str]]:
    """{domain: (score, matched strength)}. Ranking embeds every company (~10 s the first time, while
    the MiniLM model loads), so it is cached. The key changes whenever something that changes the
    scores changes: a company is researched, a search adds companies, or the CV is re-parsed."""
    cv_time = cvmod.CV_JSON.stat().st_mtime if cvmod.CV_JSON.exists() else 0
    key = (*_data_key(conn), cv_time)
    with _fits_lock:
        if _fits["key"] != key:
            try:
                fits, _ = rankmod.rank(conn, cvmod.load())
                _fits["scores"] = {f.domain: (round(f.score, 2), f.matched) for f in fits}
            except FileNotFoundError:  # no CV yet: no scores, the list still works
                _fits["scores"] = {}
            _fits["key"] = key
        return _fits["scores"]


def _stage(profile_row, draft_status) -> str:
    """Where a company is in the flow: found -> researched -> drafted -> approved (or unusable)."""
    if draft_status == "approved":
        return "approved"
    if draft_status:
        return "drafted"
    if profile_row is None:
        return "found"
    return "researched" if profile_row["site_ok"] else "unusable"


# ---------- Companies ------------------------------------------------------------------------
@app.get("/api/skills")
def list_skills(conn=Depends(get_conn)):
    """The skills you can pick on the Search screen: the ones your saved companies mention, with a count.
    Kept here, not in the web app, because the ranking needs each skill's sentence: one list, never two."""
    return skillsmod.available(conn, _data_key(conn))


@app.get("/api/companies")
def list_companies(city: str = "bengaluru", industry: str = "software", skills: str = "", conn=Depends(get_conn)):
    """With ?skills=python,react the list is ranked by those skills instead of by your CV."""
    city, industry = city.strip().lower(), industry.strip().lower()
    try:
        picked = skillsmod.parse(skills)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    rows = db.list_companies(conn, city, industry, exclude_sizes=settings.load()["filter"]["drop_sizes"])
    profiles = {r["domain"]: r for r in conn.execute("SELECT domain, site_ok, facts_kept, profile_json FROM profiles")}
    drafts = {r["domain"]: r["status"] for r in conn.execute("SELECT domain, status FROM drafts")}
    fits = fit_scores(conn) if rows else {}
    by_skill = skillsmod.scores(conn, picked, _data_key(conn)) if rows and picked else {}

    companies = []
    for r in rows:
        prof, fit = profiles.get(r["domain"]), fits.get(r["domain"])
        # The researched "what they do" (checked against their site) beats the search's one-liner, like rank.py.
        what = rankmod._what_they_do(prof) if prof and prof["site_ok"] else None
        companies.append({
            "domain": r["domain"], "name": r["name"], "website": r["website"], "size": r["size"] or "unknown",
            "description": what or r["description"] or "", "fit": fit[0] if fit else None, "matched": fit[1] if fit else "",
            "stage": _stage(prof, drafts.get(r["domain"])), "facts": prof["facts_kept"] if prof else 0,
            "researched": bool(prof and prof["site_ok"]),
        })
        if picked:
            s = by_skill.get(r["domain"])
            profile = json.loads(prof["profile_json"]) if prof and prof["site_ok"] and prof["profile_json"] else None
            named = skillsmod.uses(profile, picked)
            # HYBRID ranking: the embedding guess, plus a small bonus per skill a sourced tech-stack fact names.
            companies[-1].update(skill_fit=round(s[0] + 0.05 * len(named), 2) if s else None,
                                 skill_matched=s[1] if s else "", uses=named)
    score = "skill_fit" if picked else "fit"
    companies.sort(key=lambda c: (c[score] is None, -(c[score] or 0)))  # best first, unscored last
    stages = [c["stage"] for c in companies]
    return {
        "city": city, "industry": industry, "companies": companies,
        "skills": [{"slug": s, "label": skillsmod.SKILLS[s].label} for s in picked],
        "counts": {"found": len(companies),
                   "researched": sum(s in ("researched", "drafted", "approved") for s in stages),
                   "drafted": sum(s in ("drafted", "approved") for s in stages),
                   "approved": stages.count("approved")},
    }


@app.get("/api/searches")
def saved_searches(conn=Depends(get_conn)):
    """Every city + industry saved so far, with how far each got. Cheap (no ranking), for the Search screen."""
    drop = settings.load()["filter"]["drop_sizes"]
    profiles = {r["domain"]: r for r in conn.execute("SELECT domain, site_ok FROM profiles")}
    drafts = {r["domain"]: r["status"] for r in conn.execute("SELECT domain, status FROM drafts")}
    out = []
    for pair in conn.execute("SELECT city, industry, MAX(last_seen) AS last_seen FROM companies "
                             "GROUP BY city, industry ORDER BY last_seen DESC"):
        stages = [_stage(profiles.get(r["domain"]), drafts.get(r["domain"]))
                  for r in db.list_companies(conn, pair["city"], pair["industry"], exclude_sizes=drop)]
        out.append({"city": pair["city"], "industry": pair["industry"], "last_seen": pair["last_seen"],
                    "found": len(stages),
                    "researched": sum(s in ("researched", "drafted", "approved") for s in stages),
                    "drafted": sum(s in ("drafted", "approved") for s in stages),
                    "approved": stages.count("approved")})
    return out


@app.get("/api/next-up")
def next_up(limit: int = 3, conn=Depends(get_conn)):
    """The best few companies to act on next, across every saved search: highest CV match, not approved yet,
    and not a company whose website turned out not to be theirs. For the Search screen's "Next up" card."""
    drop = settings.load()["filter"]["drop_sizes"]
    profiles = {r["domain"]: r for r in conn.execute("SELECT domain, site_ok FROM profiles")}
    drafts = {r["domain"]: r["status"] for r in conn.execute("SELECT domain, status FROM drafts")}
    fits = fit_scores(conn)
    picks = []
    for r in conn.execute("SELECT domain, name, city, industry, size FROM companies"):
        stage, fit = _stage(profiles.get(r["domain"]), drafts.get(r["domain"])), fits.get(r["domain"])
        if fit and (r["size"] or "unknown") not in drop and stage not in ("approved", "unusable"):
            picks.append({"domain": r["domain"], "name": r["name"], "city": r["city"], "industry": r["industry"],
                          "fit": fit[0], "stage": stage})
    return sorted(picks, key=lambda c: -c["fit"])[:max(1, min(limit, 10))]


@app.get("/api/companies/{domain}")
def get_company(domain: str, conn=Depends(get_conn)):
    company = _company_or_404(conn, domain)
    prof = conn.execute("SELECT * FROM profiles WHERE domain = ?", (domain,)).fetchone()
    draft = db.get_draft(conn, domain)
    fit = fit_scores(conn).get(domain)
    return {
        "company": dict(company),
        "fit": fit[0] if fit else None, "matched": fit[1] if fit else "",
        "stage": _stage(prof, draft["status"] if draft else None),
        "research": None if prof is None else {
            "site_ok": bool(prof["site_ok"]), "flags": prof["site_flags"] or "",
            "facts_kept": prof["facts_kept"], "facts_dropped": prof["facts_dropped"],
            "researched_at": prof["researched_at"],
            "profile": json.loads(prof["profile_json"]) if prof["profile_json"] else None,
        },
    }


# ---------- Drafts ---------------------------------------------------------------------------
def _review(conn, domain: str) -> dict:
    """Everything the review screen shows: the draft, its checks, the facts it may use, who to send to."""
    company = _company_or_404(conn, domain)
    profile = _usable_profile_or_409(conn, domain)
    cv = _load_cv()
    emails = [c["value"] for c in profile.get("contacts") or [] if c.get("kind") == "email"]
    # Grounding proves an address is ON their page, not that it is THEIRS (SigTuple's contact page shows
    # example addresses like ananya@hospital.com), so code flags any email not on the company's own domain.
    own = [e for e in emails if e.lower().endswith("@" + domain) or e.lower().endswith("." + domain)]
    max_words = settings.load()["drafts"]["max_words"]

    row, draft = db.get_draft(conn, domain), None
    if row:
        ctx = Context.from_json(row["context_json"]) if row["context_json"] else None
        draft = {
            "subject": row["subject"], "body": row["body"], "status": row["status"],
            "attempts": row["attempts"], "updated_at": row["updated_at"],
            "checks": json.loads(row["checks_json"] or "{}").get("checks", []),
            "chunks": [asdict(ch) for ch in ctx.chunks] if ctx else [],
        }
    return {
        "company": dict(company), "profile": profile, "draft": draft,
        "emails": {"own": own, "other": [e for e in emails if e not in own]},
        "signature": signature(cv), "word_range": [max_words - 60, max_words],
    }


@app.get("/api/drafts/{domain}")
def get_draft(domain: str, conn=Depends(get_conn)):
    return _review(conn, domain)


class DraftEdit(BaseModel):  # the request body; FastAPI rejects anything else with a 422 before our code runs
    subject: str
    body: str


@app.put("/api/drafts/{domain}")
def save_draft(domain: str, edit: DraftEdit, conn=Depends(get_conn)):
    """Save her edit. The free code checks re-run on the new text now; the LLM judge's verdicts were
    about the OLD text, so they are kept but marked stale until she asks for a re-check.
    Saving puts the status back to 'draft': an approval was for the text as it was."""
    row = db.get_draft(conn, domain)
    if row is None:
        raise HTTPException(404, "No draft to edit yet. Write one first.")
    stored = json.loads(row["checks_json"] or "{}")
    ctx = Context.from_json(row["context_json"])
    new_code = [c.model_dump() for c in judge.code_checks(Draft(subject=edit.subject, body=edit.body), ctx)]
    old_llm = [dict(c, reason="(stale: text edited, re-check with the judge) " + c["reason"].removeprefix(
        "(stale: text edited, re-check with the judge) ")) for c in stored.get("checks", []) if c["by"] == "llm"]
    stored["checks"] = new_code + old_llm
    db.save_draft(conn, domain, edit.subject, edit.body, json.dumps(stored), attempts=row["attempts"], status="draft")
    return _review(conn, domain)


class StatusChange(BaseModel):
    status: Literal["draft", "approved"]  # any other value is a 422: the API can't be asked for "sent"


@app.put("/api/drafts/{domain}/status")
def set_status(domain: str, change: StatusChange, conn=Depends(get_conn)):
    """HUMAN IN THE LOOP: only she approves; nothing is ever sent from here."""
    if db.get_draft(conn, domain) is None:
        raise HTTPException(404, "No draft to approve yet.")
    db.set_draft_status(conn, domain, change.status)
    return _review(conn, domain)


# ---------- Background jobs --------------------------------------------------------------------
@dataclass
class Job:
    id: str
    kind: str  # research / draft / recheck / search
    target: str  # the domain, or "city/industry" for a search
    state: str = "queued"  # queued -> running -> done | error
    log: list[str] = field(default_factory=list)
    # Seconds after `started` at which each log line arrived (same order as `log`). For timing the stages when
    # something feels slow ("where did the 11 minutes go?"); the page never shows it.
    times: list[float] = field(default_factory=list)
    error: str | None = None
    result: dict | None = None
    cost: dict | None = None  # seconds, LLM calls, tokens in / out (like the Streamlit pages show)
    created: float = field(default_factory=time.time)
    started: float | None = None  # when it left the queue: the page shows "running for m:ss" from here


class _LineLog(io.TextIOBase):
    """A fake stdout that appends each printed line to a job's log, so the page sees it while it runs."""

    def __init__(self, add):
        self.add, self.part = add, ""

    def write(self, s: str) -> int:
        *done, self.part = (self.part + s).split("\n")
        for line in done:
            if line.strip():
                self.add(line)
        return len(s)


# ONE worker: jobs queue and run one at a time. The free tier allows 8,000 tokens/min for ALL our
# calls, so two parallel LLM jobs would only slow each other down; and redirect_stdout (below) swaps
# the PROCESS-wide stdout, so two jobs at once would mix their logs.
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job")
_jobs: dict[str, Job] = {}
_jobs_lock = threading.Lock()
KEEP_JOBS = 50


def _run(job: Job, fn) -> None:
    job.state, job.started = "running", time.time()
    before = (llm.usage.calls, llm.usage.prompt_tokens, llm.usage.completion_tokens)
    t0 = time.monotonic()
    conn = db.connect()  # created and used in this worker thread only

    lock = threading.Lock()  # the search's two source threads both log: keep each line next to its time

    def add(line: str) -> None:
        with lock:
            job.times.append(round(time.monotonic() - t0, 1))
            job.log.append(line)

    out = _LineLog(add)
    try:
        with contextlib.redirect_stdout(out):  # research_one prints its progress (built for the CLI)
            job.result = fn(conn, add)
        job.state = "done"
    except Exception as e:  # noqa: BLE001 (any failure is shown on the page, like the Streamlit error box)
        job.error, job.state = f"{type(e).__name__}: {e}", "error"
    finally:
        conn.close()
        out.write("\n")  # flush a last line printed without a newline
        calls, tin, tout = (now - b for now, b in zip(
            (llm.usage.calls, llm.usage.prompt_tokens, llm.usage.completion_tokens), before))
        job.cost = {"seconds": round(time.monotonic() - t0, 1), "calls": calls, "tokens_in": tin, "tokens_out": tout}


def _submit(kind: str, target: str, fn) -> Job:
    """Start a job, unless the same one is already queued or running: then return that one.
    (A double click, or two open tabs, must not spend the LLM quota twice.)"""
    with _jobs_lock:
        for job in _jobs.values():
            if job.kind == kind and job.target == target and job.state in ("queued", "running"):
                return job
        job = Job(id=uuid.uuid4().hex[:12], kind=kind, target=target)
        _jobs[job.id] = job
        for old in sorted(_jobs.values(), key=lambda j: j.created)[:-KEEP_JOBS]:
            if old.state in ("done", "error"):
                del _jobs[old.id]
    _executor.submit(_run, job, fn)
    return job


@app.get("/api/jobs")
def list_jobs():
    """Recent jobs, newest first. A page that reloads mid-job finds its running job here."""
    return [asdict(j) for j in sorted(_jobs.values(), key=lambda j: j.created, reverse=True)]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "No such job (jobs are forgotten when the API restarts).")
    return asdict(job)


@app.post("/api/companies/{domain}/research", status_code=202)
def start_research(domain: str, conn=Depends(get_conn)):
    """Crawl up to 7 pages, 1 LLM call (~4k tokens), embed the pages. About 15-60 s."""
    _company_or_404(conn, domain)

    def work(job_conn, log):
        s = research_one(job_conn, db.get_company(job_conn, domain))
        return {"site_ok": s["site_ok"], "facts_kept": s["kept"], "facts_dropped": len(s["dropped"]),
                "flags": s["flags"], "errors": s["errors"]}

    return asdict(_submit("research", domain, work))


@app.post("/api/drafts/{domain}/generate", status_code=202)
def start_draft(domain: str, conn=Depends(get_conn)):
    """Write, judge, and rewrite once if a check fails: 2-4 LLM calls, 1-3 minutes on the free tier.
    Replaces the current draft (and its approval)."""
    _company_or_404(conn, domain)
    _usable_profile_or_409(conn, domain)
    cv = _load_cv()

    def work(job_conn, log):
        draft, checks = draft_one(job_conn, domain, cv, log=log)
        return {"passed": sum(c.passed for c in checks), "total": len(checks)}

    return asdict(_submit("draft", domain, work))


@app.post("/api/drafts/{domain}/recheck", status_code=202)
def start_recheck(domain: str, conn=Depends(get_conn)):
    """Ask the LLM judge again about the SAVED text (1 LLM call). Keeps the approval: the text is unchanged."""
    if db.get_draft(conn, domain) is None:
        raise HTTPException(404, "No draft to check yet.")
    cv = _load_cv()

    def work(job_conn, log):
        row = db.get_draft(job_conn, domain)
        d = Draft(subject=row["subject"], body=row["body"])
        checks = judge.judge(d, Context.from_json(row["context_json"]), cv)
        db.save_draft(job_conn, domain, d.subject, d.body, checks_to_json(checks, d),
                      attempts=row["attempts"], status=row["status"])
        log(f"  {sum(c.passed for c in checks)}/{len(checks)} checks passed")
        return {"passed": sum(c.passed for c in checks), "total": len(checks)}

    return asdict(_submit("recheck", domain, work))


class SearchRequest(BaseModel):
    city: str
    industry: str


@app.post("/api/searches", status_code=202)
def start_search(req: SearchRequest):
    """OpenStreetMap + about 5 LLM calls + a check that every website loads. A few minutes."""
    city, industry = req.city.strip().lower(), req.industry.strip().lower()
    if not city or not industry:
        raise HTTPException(422, "Give both a city and an industry.")

    def work(job_conn, log):
        new, updated = db.upsert_companies(job_conn, find_companies(city, industry, log=log))
        return {"new": new, "updated": updated}

    return asdict(_submit("search", f"{city}/{industry}", work))


def main() -> None:
    import uvicorn

    # 127.0.0.1 = only this computer can reach it. The API has no login, so it must not listen on the network.
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()

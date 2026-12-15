"""Page 1 of the one-flow UI (Phase 4): search -> companies (ranked by fit) -> research -> open the draft.

Started through job_scout/app.py, which puts this page and the Phase 3 review screen in one menu.

This page only CALLS the existing pipeline functions; it contains no pipeline logic of its own:
    search   -> companies.finder.find_companies + db.upsert_companies   (Phase 1)
    rank     -> drafts.rank.rank                                         (Phase 3, free: local embeddings)
    research -> research.__main__.research_one                           (Phase 2a)
    draft    -> the review page, which calls drafts.drafter.draft_one    (Phase 3)
So the command line and the UI can never disagree about how a step works.
"""

import contextlib
import io
import json
import time

import streamlit as st

from job_scout import db, llm
from job_scout.companies import settings
from job_scout.companies.finder import find_companies
from job_scout.drafts import cv as cvmod
from job_scout.drafts import rank as rankmod
from job_scout.research.__main__ import research_one

conn = db.connect()  # one connection per re-run: SQLite connections can't cross threads (see review_app.py)
cfg = settings.load()
DROP = cfg["filter"]["drop_sizes"]


def run_logged(fn, *args):
    """Run a pipeline step, capturing what it prints, how long it took and what it cost.

    The pipeline functions print their progress (they were built for the command line). Instead of
    rewriting them to take a `log` argument, we catch stdout/stderr while they run.
    Shortcut: redirect_stdout swaps the PROCESS-wide stdout, fine for a one-person local tool,
    wrong for a multi-user server (two users' logs would mix). A real app would pass a logger in.
    Errors are caught and returned, so a failure shows as a red box on the page, not a crash screen.
    """
    buf = io.StringIO()
    before = (llm.usage.calls, llm.usage.prompt_tokens, llm.usage.completion_tokens)
    t0, result, error = time.monotonic(), None, None
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            result = fn(*args)
        except Exception as e:  # noqa: BLE001 (show ANY failure to her, don't hide it)
            error = f"{type(e).__name__}: {e}"
    calls, tin, tout = (now - b for now, b in zip(
        (llm.usage.calls, llm.usage.prompt_tokens, llm.usage.completion_tokens), before))
    cost = f"{time.monotonic() - t0:.0f}s · {calls} LLM calls · {tin + tout:,} tokens ({tin:,} in / {tout:,} out)"
    return result, buf.getvalue(), cost, error


def show_run(title: str) -> None:
    """Show the log of the last step (kept in session_state so it survives the re-run)."""
    run = st.session_state.get("last_run")
    if run and run["title"] == title:
        del st.session_state["last_run"]  # show once
        (st.error if run["error"] else st.success)(f"{title}: {run['error'] or 'done'} · {run['cost']}")
        with st.expander("Log", expanded=bool(run["error"])):
            st.code(run["log"] or "(no output)", language=None)


@st.cache_data(show_spinner="Scoring fit with local embeddings (free, no LLM)...")
def fit_scores(_profiles_version: str) -> dict[str, tuple[float, str]]:
    """{domain: (score, matched strength)}. Cached: the argument changes whenever a company is
    researched, which is the only thing that changes the scores (a free, simple cache key)."""
    try:
        cv = cvmod.load()
    except FileNotFoundError:
        return {}
    fits, _ = rankmod.rank(db.connect(), cv)
    return {f.domain: (round(f.score, 2), f.matched) for f in fits}


st.title("Job Scout")
st.caption("Find small companies → research them → draft an email you review. Nothing is ever sent.")

# ---------- Step 1: search -------------------------------------------------------------
st.header("1 · Search")
industries = ", ".join(cfg["osm"]["industry_tags"])
c1, c2 = st.columns(2)
city = c1.text_input("City", value=st.session_state.get("city", "bengaluru")).strip().lower()
industry = c2.text_input("Industry", value=st.session_state.get("industry", "software"),
                         help=f"OpenStreetMap knows: {industries}. Other words only use the LLM source.").strip().lower()
st.session_state.update(city=city, industry=industry)

if st.button("Run a new search", help="OpenStreetMap + about 5 LLM calls (brainstorm + size estimates) "
                                      "+ a check that every website loads. Takes a few minutes."):
    with st.spinner(f"Searching {industry} companies in {city}..."):
        def search():
            companies = find_companies(city, industry)
            return db.upsert_companies(conn, companies)
        saved, log, cost, error = run_logged(search)
    st.session_state["last_run"] = {"title": "Search", "log": log, "cost": cost,
                                    "error": error or ("" if saved else "nothing saved")}
    st.rerun()
show_run("Search")

# ---------- Step 2: companies, best fit first -------------------------------------------
rows = db.list_companies(conn, city, industry, exclude_sizes=DROP)
if not rows:
    st.info(f"No saved companies for '{industry}' in '{city}' yet. Click **Run a new search**.")
    st.stop()

profiles = {r["domain"]: r for r in conn.execute("SELECT domain, site_ok, facts_kept, site_flags, researched_at FROM profiles")}
drafts = {r["domain"]: r["status"] for r in conn.execute("SELECT domain, status FROM drafts")}
version = f"{len(profiles)}-{max((p['researched_at'] for p in profiles.values()), default='')}"
fits = fit_scores(version)


def research_label(domain: str) -> str:
    p = profiles.get(domain)
    if p is None:
        return "–"
    return f"✅ {p['facts_kept']} facts" if p["site_ok"] else "⚠ not usable"


table = sorted(
    ({"fit": fits.get(r["domain"], (None, ""))[0], "company": r["name"], "domain": r["domain"],
      "size": r["size"] or "unknown", "researched": research_label(r["domain"]),
      "draft": drafts.get(r["domain"], "–"), "best match": fits.get(r["domain"], (None, ""))[1],
      "description": r["description"] or ""} for r in rows),
    key=lambda t: (t["fit"] is None, -(t["fit"] or 0)),  # best fit first; companies with no text last
)

st.header(f"2 · Companies ({len(table)})")
st.caption("Fit = cosine similarity between the company's description and your closest CV strength "
           "(local embeddings, free). A sieve for you, not a decision. Large companies are hidden.")
st.dataframe(table, hide_index=True, height=320,
             column_config={"fit": st.column_config.NumberColumn(format="%.2f")})

by_domain = {t["domain"]: t for t in table}
domain = st.selectbox(
    "Pick a company", list(by_domain),
    format_func=lambda d: f"{by_domain[d]['fit'] or '–'} · {by_domain[d]['company']} ({d}) · {by_domain[d]['researched']}",
    key="find_domain",
)
company = db.get_company(conn, domain)

# ---------- Step 3: profile (research it if needed) -------------------------------------
st.header(f"3 · Profile: {company['name']}")
left, right = st.columns([3, 2], gap="large")
with left:
    st.write(f"{company['website']} · size: {company['size'] or 'unknown'} · found by: {company['sources']}")
    if company["description"]:
        st.caption(f"Phase 1 description: {company['description']}")
    prof = conn.execute("SELECT * FROM profiles WHERE domain = ?", (domain,)).fetchone()
    if prof is None:
        st.info("Not researched yet.")
    elif not prof["site_ok"]:
        st.warning(f"Researched, but the website isn't usable: {prof['site_flags'] or 'no reason saved'}")
    else:
        p = json.loads(prof["profile_json"])
        if p.get("what_they_do"):
            st.write(f"**What they do:** {p['what_they_do']['value']} ([source]({p['what_they_do']['source_url']}))")
        for kind in ("products", "clients", "tech_stack"):
            if p.get(kind):
                st.write(f"**{kind.replace('_', ' ').title()}:** " + "; ".join(f["value"] for f in p[kind]))
        st.caption(f"{prof['facts_kept']} facts kept, {prof['facts_dropped']} dropped by the grounding check · "
                   f"researched {prof['researched_at'][:10]}" + (f" · flags: {prof['site_flags']}" if prof["site_flags"] else ""))
with right:
    label = "Research again" if prof else "Research this company"
    if st.button(label, type="primary" if prof is None else "secondary",
                 help="Crawl up to 7 pages politely (robots.txt, 1 s between requests), then 1 LLM call "
                      "(~3-5k tokens) for the grounded profile, then embed the pages (free)."):
        with st.spinner(f"Researching {company['name']} (about 15-60 s)..."):
            _, log, cost, error = run_logged(research_one, conn, company)
        st.session_state["last_run"] = {"title": "Research", "log": log, "cost": cost, "error": error}
        st.rerun()
    show_run("Research")

# ---------- Step 4: the draft ------------------------------------------------------------
st.header("4 · Draft")
if prof is None or not prof["site_ok"]:
    st.caption("A draft needs a usable profile first (step 3).")
else:
    status = drafts.get(domain)
    st.write(f"Draft status: **{status or 'no draft yet'}**")
    if st.button("Open the draft screen →" if status else "Write the draft →", type="primary",
                 help="Opens the review screen for this company. Writing a draft there = 2-4 LLM calls (~20k tokens)."):
        st.switch_page("review_app.py", query_params={"domain": domain})  # the URL says which company to open

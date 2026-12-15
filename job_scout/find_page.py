"""Page 1 of the one-flow UI (Phase 4): search -> companies (ranked by fit) -> research -> open the draft.

Started through job_scout/app.py, which puts this page and the Phase 3 review screen in one menu.

This page only CALLS the existing pipeline functions; it contains no pipeline logic of its own:
    search   -> companies.finder.find_companies + db.upsert_companies   (Phase 1)
    rank     -> drafts.rank.rank                                         (Phase 3, free: local embeddings)
    research -> research.__main__.research_one                           (Phase 2a)
    draft    -> the review page, which calls drafts.drafter.draft_one    (Phase 3)
So the command line and the UI can never disagree about how a step works.

Layout (UI polish): summary numbers on top, a search bar, then a master-detail view: the company
table on the left (click a row), the selected company's card on the right with its next action.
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
        state = "error" if run["error"] else "complete"
        with st.status(f"{title}: {run['error'] or 'done'} · {run['cost']}", state=state, expanded=bool(run["error"])):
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


def chips(values: list[str], color: str) -> str:
    """Values as small coloured tags (Streamlit markdown badges). Brackets would end the badge, so swap them."""
    clean = (v.replace("[", "(").replace("]", ")") for v in values)
    return " ".join(f":{color}-badge[{v}]" for v in clean)


# ---------- Header + summary numbers --------------------------------------------------
st.title("Job Scout")
st.caption("Find small companies, research what they really do, and draft an email you review yourself. "
           "Nothing is ever sent.")

st.session_state.setdefault("city", "bengaluru")
st.session_state.setdefault("industry", "software")
city, industry = st.session_state["city"], st.session_state["industry"]

rows = db.list_companies(conn, city, industry, exclude_sizes=DROP)
profiles = {r["domain"]: r for r in conn.execute("SELECT domain, site_ok, facts_kept, site_flags, researched_at FROM profiles")}
drafts = {r["domain"]: r["status"] for r in conn.execute("SELECT domain, status FROM drafts")}
domains_here = {r["domain"] for r in rows}

m1, m2, m3, m4 = st.columns(4)
m1.metric("Companies", len(rows), border=True, help="Small/mid companies saved for this search (large ones hidden)")
m2.metric("Researched", sum(1 for d in domains_here if profiles.get(d) and profiles[d]["site_ok"]), border=True)
m3.metric("Drafts", sum(1 for d in domains_here if d in drafts), border=True)
m4.metric("Approved", sum(1 for d in domains_here if drafts.get(d) == "approved"), border=True)

# ---------- Search bar -----------------------------------------------------------------
with st.container(border=True):
    c1, c2, c3 = st.columns([2, 2, 1.2], vertical_alignment="bottom")
    new_city = c1.text_input("City", value=city, icon=":material/location_on:").strip().lower()
    new_industry = c2.text_input("Industry", value=industry, icon=":material/work:",
                                 help="OpenStreetMap knows: " + ", ".join(cfg["osm"]["industry_tags"])
                                      + ". Other words use only the LLM source.").strip().lower()
    run_search = c3.button("New search", icon=":material/travel_explore:", width="stretch",
                           help="OpenStreetMap + about 5 LLM calls + a check that every website loads. A few minutes.")
    if (new_city, new_industry) != (city, industry):  # typing a new city/industry shows what's saved for it
        st.session_state.update(city=new_city, industry=new_industry, selected=None)
        st.rerun()
    if run_search:
        with st.spinner(f"Searching {industry} companies in {city}..."):
            def search():
                return db.upsert_companies(conn, find_companies(city, industry))
            _, log, cost, error = run_logged(search)
        st.session_state["last_run"] = {"title": "Search", "log": log, "cost": cost, "error": error}
        st.rerun()
    show_run("Search")

if not rows:
    st.info(f"No saved companies for **{industry}** in **{city}** yet. Click **New search**.", icon=":material/search:")
    st.stop()

# ---------- Master (table) / detail (card) ---------------------------------------------
version = f"{len(profiles)}-{max((p['researched_at'] for p in profiles.values()), default='')}"
fits = fit_scores(version)


def stage(domain: str) -> str:
    p = profiles.get(domain)
    if drafts.get(domain) == "approved":
        return "✅ Approved"
    if domain in drafts:
        return "📝 Drafted"
    if p and p["site_ok"]:
        return f"🔎 Researched ({p['facts_kept']} facts)"
    if p:
        return "⚠️ Site not usable"
    return "Found"


table = sorted(
    ({"company": r["name"], "fit": fits.get(r["domain"], (None, ""))[0], "status": stage(r["domain"]),
      "size": r["size"] or "unknown", "website": r["website"], "domain": r["domain"],
      "matches": fits.get(r["domain"], (None, ""))[1], "about": r["description"] or ""} for r in rows),
    key=lambda t: (t["fit"] is None, -(t["fit"] or 0)),  # best fit first; companies with no text last
)

left, right = st.columns([1.35, 1], gap="large")

with left:
    st.subheader("Companies")
    query = st.text_input("Filter", placeholder="Filter by name, domain or description", icon=":material/filter_list:",
                          label_visibility="collapsed").strip().lower()
    shown = [t for t in table if not query or query in f"{t['company']} {t['domain']} {t['about']}".lower()]
    event = st.dataframe(
        shown, hide_index=True, height=520, key="company_table", on_select="rerun", selection_mode="single-row",
        column_order=["company", "fit", "status", "size", "website"],
        column_config={
            "company": st.column_config.TextColumn("Company", width="medium"),
            "fit": st.column_config.ProgressColumn("Fit", format="%.2f", min_value=0, max_value=0.6, width="small",
                                                   help="Similarity to your closest CV strength (local embeddings, "
                                                        "free). ~0.45+ is a strong match. A sieve, not a decision."),
            "status": st.column_config.TextColumn("Status", width="medium"),
            "size": st.column_config.TextColumn("Size", width="small"),
            "website": st.column_config.LinkColumn("Website", display_text=r"https?://(?:www\.)?([^/:]+).*"),
        },
    )
    if event.selection.rows:  # a click selects a company; remember it (the table can lose its selection on re-runs)
        st.session_state["selected"] = shown[event.selection.rows[0]]["domain"]
    st.caption(f"{len(shown)} of {len(table)} shown · best fit first · large companies hidden · click a row to open it")

domain = st.session_state.get("selected")
if domain not in domains_here:
    domain = table[0]["domain"]  # nothing picked yet: show the best fit
company = db.get_company(conn, domain)
prof = conn.execute("SELECT * FROM profiles WHERE domain = ?", (domain,)).fetchone()
draft_status = drafts.get(domain)
fit, matched = fits.get(domain, (None, ""))

with right, st.container(border=True):
    st.subheader(company["name"])
    line = f"[{company['domain']}]({company['website']}) · {company['size'] or 'unknown'} size"
    if fit is not None:
        line += f" · fit **{fit:.2f}**"
    st.markdown(line)
    if matched:
        st.caption(f"Closest to your strength: *{matched}*")

    # Progress track: where this company is in the flow
    usable = bool(prof and prof["site_ok"])
    steps = [("Found", True), ("Researched", usable), ("Drafted", draft_status is not None),
             ("Approved", draft_status == "approved")]
    st.markdown(" → ".join(f":green-badge[✓ {name}]" if done else f":gray-badge[{name}]" for name, done in steps))

    if prof is None:
        st.info(company["description"] or "No description yet.", icon=":material/info:")
        st.write("Not researched yet. Research reads up to 7 of their pages politely and extracts facts, "
                 "each with a source quote that code checks.")
    elif not usable:
        st.warning(f"The website isn't usable: {prof['site_flags'] or 'no reason saved'}", icon=":material/warning:")
    else:
        p = json.loads(prof["profile_json"])
        if p.get("what_they_do"):
            st.markdown(f"**What they do**  \n{p['what_they_do']['value']} "
                        f"[↗]({p['what_they_do']['source_url']})")
        for kind, label, color in (("products", "Products & services", None), ("clients", "Clients", "blue"),
                                   ("tech_stack", "Tech stack", "violet")):
            values = [f["value"] for f in p.get(kind) or []]
            if not values:
                continue
            st.markdown(f"**{label}**")
            if color:
                st.markdown(chips(values, color))
            else:
                st.markdown("\n".join(f"- {v}" for v in values[:6]))
        st.caption(f"{prof['facts_kept']} facts kept · {prof['facts_dropped']} dropped by the grounding check · "
                   f"researched {prof['researched_at'][:10]}")

    st.divider()
    b1, b2 = st.columns(2)
    if usable:
        if b1.button("Open draft" if draft_status else "Write the draft", type="primary", width="stretch",
                     icon=":material/edit_note:", help="Opens the review screen. Writing a draft = 2-4 LLM calls."):
            st.switch_page("review_app.py", query_params={"domain": domain})  # the URL says which company to open
    research_btn = (b2 if usable else b1).button(
        "Research again" if prof else "Research this company", type="secondary" if usable else "primary",
        width="stretch", icon=":material/manage_search:",
        help="Crawl up to 7 pages (robots.txt, 1 s between requests), 1 LLM call (~4k tokens), embed the pages (free).")
    if research_btn:
        with st.spinner(f"Researching {company['name']} (about 15-60 s)..."):
            _, log, cost, error = run_logged(research_one, conn, company)
        st.session_state.update(last_run={"title": "Research", "log": log, "cost": cost, "error": error},
                                selected=domain)
        st.rerun()
    show_run("Research")

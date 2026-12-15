"""Review screen (Phase 3): company profile on the left, the draft on the right.

    python -m streamlit run job_scout/review_app.py      (inside WSL, from the project folder)

HUMAN IN THE LOOP: the pipeline only ever produces 'draft'. Only she can mark one 'approved',
and nothing is ever sent from here: she copies the text into her own email.

Streamlit basics used here:
  - The whole script re-runs top to bottom on every click. Values that must survive a re-run live
    in st.session_state (a dict Streamlit keeps per browser tab).
  - A SQLite connection only works in the thread that created it, and Streamlit runs each re-run
    in its own thread, so we open a fresh (cheap) connection per run.
"""

import json

import streamlit as st

from job_scout import db, llm
from job_scout.drafts import cv as cvmod
from job_scout.drafts import judge
from job_scout.drafts.context import Context
from job_scout.drafts.drafter import checks_to_json, draft_one
from job_scout.drafts.writer import Draft, full_text

st.set_page_config(page_title="Job Scout: review drafts", layout="wide")
conn = db.connect()
cv = cvmod.load()

# ---------- Sidebar: pick a company ----------------------------------------------------
rows = db.list_draftable(conn)
ICON = {"approved": "✅", "draft": "📝", None: "·"}
st.sidebar.title("Job Scout")
st.sidebar.caption("Drafts are never sent. Approve, then copy into your own email.")
if not rows:
    st.info("No researched companies yet. Run: python -m job_scout.research <domain>")
    st.stop()
labels = {r["domain"]: f"{ICON.get(r['status'], '·')} {r['name']}" for r in rows}
# Phase 4: the open company lives in the URL (?domain=searce.com): the Find page links here with it, a
# refresh keeps it, and it can be bookmarked. (A session_state hand-over was tried first and lost the value.)
options = list(labels)
wanted = st.query_params.get("domain")
domain = st.sidebar.radio("Company", options, index=options.index(wanted) if wanted in labels else 0,
                          format_func=labels.get)
st.query_params["domain"] = domain
done = sum(r["status"] == "approved" for r in rows)
st.sidebar.progress(done / len(rows), text=f"{done}/{len(rows)} approved")

company = db.get_company(conn, domain)
profile_row = conn.execute("SELECT profile_json FROM profiles WHERE domain = ?", (domain,)).fetchone()
profile = json.loads(profile_row["profile_json"])
draft_row = db.get_draft(conn, domain)


def regenerate() -> None:
    with st.spinner("Writing and judging (2-4 LLM calls, about 1-3 minutes on the free tier)..."):
        log = []
        before = (llm.usage.calls, llm.usage.prompt_tokens, llm.usage.completion_tokens)
        try:
            draft_one(conn, domain, cv, log=log.append)
        except Exception as e:  # show any failure on the page instead of a crash screen
            st.error(f"Drafting failed: {e}")
        calls, tin, tout = (a - b for a, b in zip(
            (llm.usage.calls, llm.usage.prompt_tokens, llm.usage.completion_tokens), before))
        log.append(f"cost: {calls} LLM calls · {tin + tout:,} tokens ({tin:,} in / {tout:,} out)")  # Phase 4
        st.session_state["log"] = log
    for key in (f"subject_{domain}", f"body_{domain}"):  # forget the old widget text
        st.session_state.pop(key, None)
    st.rerun()


left, right = st.columns([2, 3], gap="large")

# ---------- Left: what we know about the company --------------------------------------
with left:
    st.header(company["name"])
    st.write(company["website"])
    if profile.get("what_they_do"):
        st.write(f"**What they do:** {profile['what_they_do']['value']} "
                 f"([source]({profile['what_they_do']['source_url']}))")
    for kind in ("products", "clients", "tech_stack"):
        if profile.get(kind):
            st.markdown(f"**{kind.replace('_', ' ').title()}**")
            st.markdown("\n".join(f"- {f['value']} ([source]({f['source_url']}))" for f in profile[kind]))
    emails = [c["value"] for c in profile.get("contacts") or [] if c.get("kind") == "email"]
    # Grounding only proves the address is ON their page, not that it's THEIRS: SigTuple's contact page shows
    # example addresses like ananya@hospital.com. So code flags any email not on the company's own domain.
    own = [e for e in emails if e.lower().endswith("@" + domain) or e.lower().endswith("." + domain)]
    other = [e for e in emails if e not in own]
    if own:
        st.markdown("**Email to send to:** " + ", ".join(f"`{e}`" for e in own))
    if other:
        st.caption("⚠ On their page but not their domain (probably examples or clients): " + ", ".join(other))
    if draft_row and draft_row["context_json"]:
        ctx = Context.from_json(draft_row["context_json"])
        st.markdown("**Passages the writer was given (RAG)**")
        for i, ch in enumerate(ctx.chunks, 1):
            with st.expander(f"C{i} · matched '{ch.matched_strength}' · distance {ch.distance}"):
                st.write(ch.text)
                st.caption(ch.url)

# ---------- Right: the draft -----------------------------------------------------------
with right:
    if draft_row is None:
        st.subheader("No draft yet")
        if st.button("Write a draft", type="primary"):
            regenerate()
        st.stop()

    status = draft_row["status"]
    st.subheader(f"Draft · {ICON[status]} {status}")
    subject = st.text_input("Subject", value=draft_row["subject"], key=f"subject_{domain}")
    body = st.text_area("Body (the signature is added below automatically)", value=draft_row["body"],
                        height=330, key=f"body_{domain}")
    edited = subject != draft_row["subject"] or body != draft_row["body"]
    st.caption(f"{len(body.split())} words · signature: " + full_text("", cv).strip().replace("\n", " / "))

    c1, c2, c3, c4 = st.columns(4)
    if c1.button("Save edit", disabled=not edited):
        # Free code checks re-run now; the judge's verdicts were about the OLD text, so mark them stale.
        stored = json.loads(draft_row["checks_json"] or "{}")
        ctx = Context.from_json(draft_row["context_json"])
        new_checks = [c.model_dump() for c in judge.code_checks(Draft(subject=subject, body=body), ctx)]
        old_llm = [dict(c, reason="(stale: text edited, re-check with the judge) " + c["reason"])
                   for c in stored.get("checks", []) if c["by"] == "llm"]
        stored["checks"] = new_checks + old_llm
        db.save_draft(conn, domain, subject, body, json.dumps(stored), attempts=draft_row["attempts"])
        st.rerun()
    if c2.button("Re-check with judge", disabled=edited, help="1 LLM call on the saved text"):
        ctx = Context.from_json(draft_row["context_json"])
        d = Draft(subject=draft_row["subject"], body=draft_row["body"])
        with st.spinner("Judging..."):
            checks = judge.judge(d, ctx, cv)
        db.save_draft(conn, domain, d.subject, d.body, checks_to_json(checks, d), attempts=draft_row["attempts"])
        st.rerun()
    if c3.button("Regenerate", help="New draft: 2-4 LLM calls. Replaces the current text."):
        regenerate()
    if status == "approved":
        if c4.button("Unapprove"):
            db.set_draft_status(conn, domain, "draft")
            st.rerun()
    elif c4.button("Approve", type="primary", disabled=edited, help="Save your edits first"):
        db.set_draft_status(conn, domain, "approved")
        st.rerun()

    for line in st.session_state.pop("log", []):
        st.caption(line)

    # The judge's checklist for the saved text
    checks = json.loads(draft_row["checks_json"] or "{}").get("checks", [])
    if checks:
        passed = sum(c["passed"] for c in checks)
        with st.expander(f"Quality checks: {passed}/{len(checks)} passed", expanded=passed < len(checks)):
            for c in checks:
                mark = "✅" if c["passed"] else "❌"
                st.markdown(f"{mark} **{c['name']}** ({c['by']}): {c['reason']}")

    st.markdown("**Copy this into your email**")
    st.code(f"Subject: {draft_row['subject']}\n\n{full_text(draft_row['body'], cv)}", language=None)

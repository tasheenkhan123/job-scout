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

st.set_page_config(page_title="Job Scout: review drafts", layout="wide")  # only used when run on its own
conn = db.connect()
cv = cvmod.load()

# ---------- Sidebar: pick a company ----------------------------------------------------
rows = db.list_draftable(conn)
ICON = {"approved": "✅", "draft": "📝", None: "○"}
STATUS_BADGE = {"approved": ":green-badge[✓ Approved]", "draft": ":orange-badge[Draft: needs your review]"}
with st.sidebar:
    try:
        st.page_link("find_page.py", label="Back to companies", icon=":material/arrow_back:")
    except Exception:  # noqa: BLE001 (review_app.py started on its own: there is no Find page to link to)
        pass
    st.subheader("Drafts")
    st.caption("Nothing is ever sent. Approve, then copy it into your own email.")
if not rows:
    st.info("No researched companies yet. Research one on the Find page first.", icon=":material/info:")
    st.stop()
labels = {r["domain"]: f"{ICON.get(r['status'], '○')}  {r['name']}" for r in rows}
# Phase 4: the open company lives in the URL (?domain=searce.com): the Find page links here with it, a
# refresh keeps it, and it can be bookmarked. (A session_state hand-over was tried first and lost the value.)
options = list(labels)
wanted = st.query_params.get("domain")
domain = st.sidebar.radio("Company", options, index=options.index(wanted) if wanted in labels else 0,
                          format_func=labels.get, label_visibility="collapsed")
st.query_params["domain"] = domain
done = sum(r["status"] == "approved" for r in rows)
st.sidebar.progress(done / len(rows), text=f"{done} of {len(rows)} approved")

company = db.get_company(conn, domain)
profile_row = conn.execute("SELECT profile_json FROM profiles WHERE domain = ?", (domain,)).fetchone()
profile = json.loads(profile_row["profile_json"])
draft_row = db.get_draft(conn, domain)

emails = [c["value"] for c in profile.get("contacts") or [] if c.get("kind") == "email"]
# Grounding only proves the address is ON their page, not that it's THEIRS: SigTuple's contact page shows
# example addresses like ananya@hospital.com. So code flags any email not on the company's own domain.
own = [e for e in emails if e.lower().endswith("@" + domain) or e.lower().endswith("." + domain)]
other = [e for e in emails if e not in own]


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


# ---------- Header -----------------------------------------------------------------------
st.title(company["name"])
status = draft_row["status"] if draft_row else None
checks = json.loads(draft_row["checks_json"] or "{}").get("checks", []) if draft_row else []
passed = sum(c["passed"] for c in checks)
header = [f"[{domain}]({company['website']})", STATUS_BADGE.get(status, ":gray-badge[No draft yet]")]
if checks:
    header.append(f":{'green' if passed == len(checks) else 'red'}-badge[{passed}/{len(checks)} checks passed]")
st.markdown("  ·  ".join(header))

email_col, info_col = st.columns([3, 2], gap="large")

# ---------- Left: the email (the thing she works on) ---------------------------------------
with email_col, st.container(border=True):
    if draft_row is None:
        st.subheader("No draft yet")
        st.write("Writing one takes 2-4 LLM calls (about 1-3 minutes on the free tier): write, judge, "
                 "and one rewrite if any check fails.")
        if st.button("Write a draft", type="primary", icon=":material/edit_note:"):
            regenerate()
    else:
        edit_tab, preview_tab, checks_tab = st.tabs(
            ["Edit", "Preview & copy", f"Checks ({passed}/{len(checks)})" if checks else "Checks"])
        with edit_tab:
            subject = st.text_input("Subject", value=draft_row["subject"], key=f"subject_{domain}")
            body = st.text_area("Body (greeting included; the signature is added automatically)",
                                value=draft_row["body"], height=320, key=f"body_{domain}")
            edited = subject != draft_row["subject"] or body != draft_row["body"]
            words = len(body.split())
            st.caption(f"{words} words (90-150 is the target) · signature: "
                       + full_text("", cv).strip().replace("\n", " / ")
                       + ("  ·  **unsaved changes**" if edited else ""))

            c1, c2, c3, c4 = st.columns(4)
            if c1.button("Save edit", disabled=not edited, width="stretch", icon=":material/save:"):
                # Free code checks re-run now; the judge's verdicts were about the OLD text, so mark them stale.
                stored = json.loads(draft_row["checks_json"] or "{}")
                ctx = Context.from_json(draft_row["context_json"])
                new_checks = [c.model_dump() for c in judge.code_checks(Draft(subject=subject, body=body), ctx)]
                old_llm = [dict(c, reason="(stale: text edited, re-check with the judge) " + c["reason"])
                           for c in stored.get("checks", []) if c["by"] == "llm"]
                stored["checks"] = new_checks + old_llm
                db.save_draft(conn, domain, subject, body, json.dumps(stored), attempts=draft_row["attempts"])
                st.rerun()
            if c2.button("Re-check", disabled=edited, width="stretch", icon=":material/fact_check:",
                         help="Ask the judge again about the saved text (1 LLM call)"):
                ctx = Context.from_json(draft_row["context_json"])
                d = Draft(subject=draft_row["subject"], body=draft_row["body"])
                with st.spinner("Judging..."):
                    new = judge.judge(d, ctx, cv)
                db.save_draft(conn, domain, d.subject, d.body, checks_to_json(new, d), attempts=draft_row["attempts"])
                st.rerun()
            if c3.button("Regenerate", width="stretch", icon=":material/refresh:",
                         help="A new draft: 2-4 LLM calls. Replaces the current text."):
                regenerate()
            if status == "approved":
                if c4.button("Unapprove", width="stretch", icon=":material/undo:"):
                    db.set_draft_status(conn, domain, "draft")
                    st.rerun()
            elif c4.button("Approve", type="primary", disabled=edited, width="stretch", icon=":material/check:",
                           help="Save your edits first"):
                db.set_draft_status(conn, domain, "approved")
                st.rerun()
            for line in st.session_state.pop("log", []):
                st.caption(line)

        with preview_tab:  # what the email will look like, then a box with a copy button (top right)
            to = own[0] if own else "(no address on their own domain: check their contact page)"
            with st.container(border=True):
                st.markdown(f"**To:** {to}  \n**Subject:** {draft_row['subject']}")
                st.divider()
                st.markdown(full_text(draft_row["body"], cv).replace("\n", "  \n"))
            st.caption("Copy (button in the corner of the box):")
            st.code(f"Subject: {draft_row['subject']}\n\n{full_text(draft_row['body'], cv)}", language=None)

        with checks_tab:
            if not checks:
                st.write("No checks saved for this text.")
            for by, title in (("code", "Rules checked by code (free, exact)"), ("llm", "Judged by the LLM")):
                group = [c for c in checks if c["by"] == by]
                if group:
                    st.markdown(f"**{title}**")
                    for c in group:
                        st.markdown(f"{'✅' if c['passed'] else '❌'} **{c['name']}**: {c['reason']}")

# ---------- Right: what the email is based on ----------------------------------------------
with info_col, st.container(border=True):
    facts_tab, rag_tab = st.tabs(["Company facts", "Passages used (RAG)"])
    with facts_tab:
        if own:
            st.markdown("**Send to:** " + ", ".join(f"`{e}`" for e in own))
        if other:
            st.caption("⚠ On their page but not their domain (probably examples or clients): " + ", ".join(other))
        if profile.get("what_they_do"):
            st.markdown(f"**What they do**  \n{profile['what_they_do']['value']} "
                        f"[↗]({profile['what_they_do']['source_url']})")
        for kind in ("products", "clients", "tech_stack"):
            if profile.get(kind):
                st.markdown(f"**{kind.replace('_', ' ').title()}**")
                st.markdown("\n".join(f"- {f['value']} [↗]({f['source_url']})" for f in profile[kind]))
        st.caption("↗ = the page the fact was quoted from (every fact passed the grounding check)")
    with rag_tab:
        if draft_row and draft_row["context_json"]:
            ctx = Context.from_json(draft_row["context_json"])
            st.caption("The page passages closest to your CV strengths, given to the writer.")
            for i, ch in enumerate(ctx.chunks, 1):
                with st.expander(f"C{i} · {ch.matched_strength} · distance {ch.distance}"):
                    st.write(ch.text)
                    st.caption(ch.url)
        else:
            st.write("Shown after the first draft.")

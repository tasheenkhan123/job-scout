"""The one-flow UI (Phase 4): one Streamlit app, two pages in a menu.

    python -m streamlit run job_scout/app.py --server.address 127.0.0.1     (inside WSL, project folder)

    1. Find & research (find_page.py): search -> companies ranked by fit -> research one
    2. Review drafts   (review_app.py, Phase 3): write / judge / edit / approve the email

st.navigation is Streamlit's multi-page router: this file runs on every click, then runs the
chosen page. The Phase 3 review screen is reused as-is (it still runs on its own too).
"""

import streamlit as st

st.set_page_config(page_title="Job Scout", layout="wide")
page = st.navigation([
    st.Page("find_page.py", title="Find & research", icon="🔎", default=True),
    st.Page("review_app.py", title="Review drafts", icon="✉️"),
])
page.run()

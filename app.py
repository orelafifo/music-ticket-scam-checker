"""Music Ticket Scam Checker app.

Run with:  streamlit run app.py
Developer mode (what Step 1 hands to Step 2):  streamlit run app.py -- --debug

This file sets up the pages, the sidebar and the disclaimer at the bottom of every page.
The checker itself is app_pages/check.py.
"""

from __future__ import annotations

import sys

import streamlit as st

from scam_checker.local_ai import AI_MODEL_MISSING, AI_READY, LOCAL_MODEL, ai_status


@st.cache_data(ttl=30, show_spinner=False)
def cached_ai_status() -> str:
    return ai_status()


def show_sidebar() -> None:
    with st.sidebar:
        status = cached_ai_status()
        if status == AI_READY:
            st.success(f"🟢 Local AI ready ({LOCAL_MODEL})")
        elif status == AI_MODEL_MISSING:
            st.warning("⚠️ The checker isn't ready yet. Please try again later.")
            if "--debug" in sys.argv[1:]:  # the terminal command is for whoever runs the checker, not users
                st.caption(f"Developer mode: the AI model isn't downloaded. Run: ollama pull {LOCAL_MODEL}")
        else:
            st.error("🔴 Ollama isn't running. Open the Ollama app, then refresh this page.")
        with st.expander("🔒 Your privacy", expanded=True):
            st.markdown(
                "- The AI runs **on this computer**, not online\n"
                "- Names, phone numbers and emails are removed before checking\n"
                "- Only the **artist name** and **website address** are looked up online\n"
                "- Nothing from your screenshot is saved"
            )


# Accessibility check (WCAG AA needs 4.5:1 for small text). Streamlit fades captions to 60%,
# which makes the grey text 3.9:1 and links inside them 3.0:1, and the theme has no setting
# for either. A solid grey instead gives 6.5:1, and caption links use the theme blue (5.5:1).
ACCESSIBILITY_STYLE = """<style>
[data-testid="stCaptionContainer"] { opacity: 1; color: #5F5E5D; }
[data-testid="stCaptionContainer"] a { color: #1A64D6; }
/* Keyboard focus on the page links was only a faint grey tint (WCAG 2.4.7 Focus visible). */
[data-testid="stTopNavLink"]:focus-visible, [data-testid="stSidebarNavLink"]:focus-visible {
    outline: 3px solid #1A64D6; outline-offset: 2px;
}
/* Long labels wrap onto a second line instead of ending in "...". */
[data-testid="stMetricLabel"] *, [data-testid="stMetricDelta"] *, [data-testid="stPageLink"] * {
    white-space: normal !important; overflow: visible;
}
</style>"""


DISCLAIMER = (
    "**Disclaimer:** The Music Ticket Scam Checker gives guidance only. Its risk scores are estimates based on "
    "warning signs, not proof. A score of over 99% doesn't mean a listing is definitely a scam, and a low score "
    "doesn't mean it's safe. The decision to buy is always yours, and we aren't liable for any losses."
)


def show_disclaimer() -> None:
    """The footer on every page."""
    with st.container(key="disclaimer"):
        st.divider()
        st.caption(DISCLAIMER)


def keep_check_answers() -> None:
    """Streamlit forgets a page's answers when the user opens another page. Copying them into
    session state here, on every page, keeps them. The upload box can't be set this way:
    check.py keeps the screenshot itself."""
    for key in list(st.session_state):
        if str(key).startswith("check-") and not str(key).startswith("check-screenshot"):
            st.session_state[key] = st.session_state[key]


st.set_page_config(page_title="Music Ticket Scam Checker", page_icon="🎟️", layout="wide")
st.html(ACCESSIBILITY_STYLE)
keep_check_answers()
show_sidebar()
pages = [
    st.Page("app_pages/home.py", title="Why it matters", icon="🏠", default=True),
    st.Page("app_pages/check.py", title="Check a listing", icon="🔍", url_path="check"),
    st.Page("app_pages/how_it_works.py", title="How it works", icon="⚙️", url_path="how-it-works"),
    st.Page("app_pages/spot_the_scam.py", title="Spot the scam", icon="🚩", url_path="spot-the-scam"),
]
page = st.navigation(pages, position="top")
page_area = st.container()
show_disclaimer()  # drawn before the page runs, so it is there even while a page is still working
with page_area:
    page.run()

"""How it works: the three steps and the safety features, in plain English."""

import streamlit as st

from scam_checker.scoring.scorer import ScoringModel
from scam_checker.step2 import MEDIUM_RISK_FROM, SCORING_FILE

st.title("⚙️ How it works")
st.write("Three steps, all on your computer. **Only the artist name and website address** are ever looked up online.")
read, ask, score = st.columns(3)
with read, st.container(border=True, height="stretch"):
    st.markdown(
        "### 1 · Read and clean\nThe AI reads the screenshot. Names, phone numbers, emails and chat titles are "
        "removed. The event and any website link are checked against public records."
    )
with ask, st.container(border=True, height="stretch"):
    st.markdown(
        "### 2 · Ask the AI\nThe AI answers 21 fixed yes/no questions about the cleaned text, using similar "
        'checked listings as examples. **It never decides "scam" itself.**'
    )
with score, st.container(border=True, height="stretch"):
    st.markdown(
        "### 3 · Score and explain\nA scoring model combines the AI's answers with yours to give Low, Medium or "
        "High risk, with the reasons. It learned from 143 examples."
    )

st.subheader("What Low, Medium and High mean")
# Read from the same settings the checker uses, so this page always matches the result.
warning_level = ScoringModel.load(SCORING_FILE).warning_level if SCORING_FILE.exists() else 0.5
low, medium, high = st.columns(3)
low.success(
    f"**🟢 Low risk** (score under {MEDIUM_RISK_FROM:.0%})\n\n"
    "No strong scam signs found. **Still pay in a protected way.**"
)
medium.warning(
    f"**🟠 Medium risk** ({MEDIUM_RISK_FROM:.0%} to under {warning_level:.0%})\n\n"
    "Some warning signs. **Check the points shown before you pay.**"
)
high.error(
    f"**🔴 High risk** ({warning_level:.0%} or more)\n\n"
    "This has strong signs of a scam. **Don't pay until you've read the "
    "points shown.** Some checks always give High risk: an event that doesn't match the official one, "
    "or a website on a scam list."
)

st.subheader("Built-in safety")
st.markdown(
    "- **Fake or oversized uploads are refused** before anything is read\n"
    "- **Hidden instructions in a listing are ignored**: the text is sent to the AI as data, never as orders\n"
    "- **Nothing personal is logged**: the check log keeps only the time, models used and result"
)

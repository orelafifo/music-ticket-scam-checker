"""Home page: what the checker is for, and why ticket scams matter."""

import streamlit as st

from scam_checker.demo_link import show_demo_link

GOV_UK = "https://www.gov.uk/government/news/16m-lost-to-gig-ticket-scams-as-public-urged-to-take-caution"
IRISH_TIMES = "https://www.irishtimes.com/world/uk/2025/04/23/oasis-fans-in-uk-have-lost-more-than-2m-to-ticket-scams"
STV = "https://news.stv.tv/entertainment/oasis-fans-falling-for-ticket-scams-have-lost-346-on-average-major-bank-finds"

START_BUTTON_STYLE = """<style>
div.st-key-start button { padding: 0.9rem 2.2rem; }
div.st-key-start button p { font-size: 1.35rem; font-weight: 700; }
</style>"""

st.title("🎟️ Music Ticket Scam Checker")
st.markdown("#### Buying tickets from someone other than the official seller? Check before you pay.")
st.write(
    "Whether you found them on social media, in a group chat, on a forum or on a website, upload a screenshot "
    "of the listing or chat. The checker reads it **on your own computer**, **removes personal details**, and tells "
    "you **how risky it looks**, with the reasons and what to do next."
)
st.markdown(START_BUTTON_STYLE, unsafe_allow_html=True)
if st.button("🔍  Start a check  →", type="primary", key="start"):
    st.switch_page("app_pages/check.py")
show_demo_link()

works, signs = st.columns(2)
with works, st.container(border=True, height="stretch"):
    st.markdown("**New here?** See the three steps behind every check.")
    st.page_link("app_pages/how_it_works.py", label="**How it works**", icon="⚙️")
with signs, st.container(border=True, height="stretch"):
    st.markdown("**Spot scams yourself:** learn the warning signs.")
    st.page_link("app_pages/spot_the_scam.py", label="**Spot the scam**", icon="🚩")

st.divider()
st.subheader("Why it matters")
lost, reports, oasis = st.columns(3)
with lost, st.container(border=True, height="stretch"):
    st.metric("Lost to gig ticket fraud in the UK, 2024", "£1.6m", "more than double 2023", delta_color="inverse")
    st.caption(f"Action Fraud, via [GOV.UK]({GOV_UK}), June 2025")
with reports, st.container(border=True, height="stretch"):
    st.metric("Gig ticket fraud reports in 2024", "≈3,700")
    st.caption(f"Almost half started with an offer on social media. Action Fraud, via [GOV.UK]({GOV_UK}), June 2025")
with oasis, st.container(border=True, height="stretch"):
    st.metric("Lost by Oasis fans to ticket scams", "£2m+")
    st.caption(
        f"Lloyds Bank, via the [Irish Times]({IRISH_TIMES}), April 2025. "
        f"Over 90% of cases started on social media ([STV News]({STV}), Nov 2024)"
    )

st.subheader("What makes this checker different")
private, explains, event = st.columns(3)
with private, st.container(border=True, height="stretch"):
    st.markdown(
        "**🔒 Private by design**\n\nThe AI runs on your computer. Names, numbers and chat titles are removed "
        "before anything is checked."
    )
with explains, st.container(border=True, height="stretch"):
    st.markdown(
        "**🧾 Explains its answer**\n\nYou get the warning signs it found, the good signs, and clear next steps, "
        "not just a score."
    )
with event, st.container(border=True, height="stretch"):
    st.markdown(
        "**✅ Checks the real event**\n\nIt compares the date and venue with Ticketmaster and Skiddle, and checks "
        "website links against public records."
    )

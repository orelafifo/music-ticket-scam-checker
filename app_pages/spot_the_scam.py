"""Spot the scam: the warning signs the checker looks for, so users can spot them too."""

import streamlit as st

WARNING_SIGNS = [
    (
        "💸 Bank transfer or Friends and Family",
        "These payments have **no buyer protection**. Pay by card or through an official resale site.",
    ),
    ("⏰ Pressure to pay now", '"Lots of interest", "need to know today". Scammers **rush you so you don\'t check**.'),
    (
        "📄 PDF or screenshot tickets",
        "They can be **copied and sold many times**. Official tickets are usually transferred in the app.",
    ),
    ("🎁 Too cheap, or a giveaway", "Big-name tickets **below face value** are a classic hook."),
    ("😢 A sad story", '"Can\'t go anymore, my nan is ill." Used to **make you trust them**.'),
    (
        "💬 Moving you to a private chat",
        "Scammers **leave the platform** so the conversation isn't seen or reported.",
    ),
]

st.title("🚩 Spot the scam yourself")
st.write("The warning signs the checker looks for, so you can spot them too.")
for row in (WARNING_SIGNS[:3], WARNING_SIGNS[3:]):
    for column, (title, body) in zip(st.columns(3), row, strict=True):
        with column, st.container(border=True, height="stretch"):  # boxes in a row match, however long the text
            st.markdown(f"**{title}**\n\n{body}")

st.subheader("Safer ways to buy")
st.markdown(
    "Use the **official seller or its face-value resale** (Ticketmaster Fan-to-Fan, Twickets, the venue's own "
    "exchange), and **pay by card**."
)
st.page_link("app_pages/check.py", label="Check a listing now", icon="🔍")

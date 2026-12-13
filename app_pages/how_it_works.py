"""How it works: the three steps and the safety features, in plain English."""

import streamlit as st

st.title("⚙️ How it works")
st.write("Three steps, all on your computer. Only the artist name and website address are ever looked up online.")
read, ask, score = st.columns(3)
with read, st.container(border=True, height=300):
    st.markdown(
        "### 1 · Read and clean\nThe AI reads the screenshot. Names, phone numbers, emails and chat titles are "
        "removed. The event and any website link are checked against public records."
    )
with ask, st.container(border=True, height=300):
    st.markdown(
        "### 2 · Ask the AI\nThe AI answers 21 fixed yes/no questions about the cleaned text, using similar "
        'checked listings as examples. It never decides "scam" itself.'
    )
with score, st.container(border=True, height=300):
    st.markdown(
        "### 3 · Score and explain\nA scoring model combines the AI's answers with yours to give Low, Medium or "
        "High risk, with the reasons. It learned from 160 practice examples (80 scams, 80 genuine): 73 real posts "
        "word for word, 54 rebuilt from news stories, and 33 made-up examples written for the project, modelled "
        "on real posts."
    )

st.subheader("Built-in safety")
st.markdown(
    "- **Fake or oversized uploads are refused** before anything is read\n"
    "- **Hidden instructions in a listing are ignored**: the text is sent to the AI as data, never as orders\n"
    "- **Nothing personal is logged**: the check log keeps only the time, models used and result"
)

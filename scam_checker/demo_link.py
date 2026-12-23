"""The optional "Watch a demo" link, shown on the home page and the Check a listing page."""

from __future__ import annotations

import streamlit as st

# A genuine listing checked from start to finish. Replace this link when a new video is recorded.
DEMO_VIDEO = "https://1drv.ms/v/c/dffa0ce008b3d696/IQDUI5Hn_PhgQLrmJzVRBftQAYlK_19hKegMmLQYGkecXdA?e=smv65h"


def show_demo_link() -> None:
    """Opens the video in a new tab, so answers already given aren't lost."""
    st.page_link(DEMO_VIDEO, label="**Watch a demo** (loading is sped up in the video)", icon="🎬")

"""The optional "Watch a demo" link, shown on the home page."""

from __future__ import annotations

import streamlit as st

# A genuine listing checked from start to finish. Replace this link when a new video is recorded.
DEMO_VIDEO = "https://1drv.ms/v/c/dffa0ce008b3d696/IQB5zm4jOZ9yRKDQKNi_FrvtAdUwixLK0SMHb0HGCXl9r0g?e=zqgdrU"


def show_demo_link() -> None:
    """Opens the video in a new tab, so the app stays open."""
    st.page_link(DEMO_VIDEO, label="**Watch a demo** (this video is sped up)", icon="🎬")

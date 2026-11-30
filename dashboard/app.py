"""RetailIQ — Marketing Decision Support System (entry point)."""

from pathlib import Path

import streamlit as st

from components.navigation import build_navigation


st.set_page_config(
    page_title="RetailIQ | Marketing Decision Support",
    page_icon=":material/insights:",
    layout="wide",
    initial_sidebar_state="expanded"
)


BASE_DIR = Path(__file__).resolve().parent

ASSETS_DIR = BASE_DIR / "assets"

VERSION = "v1.0"

SIDEBAR_FOOTER = [
    ":material/database: Data source: UCI Online Retail",
    ":material/history: Historical data: 2010–2011",
    f"RetailIQ · {VERSION}",
    "*Understand. Predict. Decide.*",
]


# Load shared CSS

css = (
    ASSETS_DIR / "styles.css"
).read_text(encoding="utf-8")

st.html(f"<style>{css}</style>")


# Application branding

st.logo(
    str(ASSETS_DIR / "logo.svg"),
    size="large",
    icon_image=str(ASSETS_DIR / "logo_icon.svg")
)


# Application navigation

page = build_navigation()


# Shared sidebar footer: product identity only. Academic details belong on
# the About & Methodology page.

with st.sidebar:

    st.caption("**Marketing Intelligence Platform**")

    st.divider()

    for line in SIDEBAR_FOOTER:
        st.caption(line)

page.run()

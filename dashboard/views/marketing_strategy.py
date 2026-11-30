"""Marketing Strategy: segment strategies, campaign templates and a planner."""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from components.layout import page_header, show_data_error
from services.campaign_service import review_flags
from services.customer_service import validate_customers
from services.data_service import (
    DataError,
    load_customers,
    load_observation_window,
    load_reviewed_transactions,
    load_segments,
)
from views import campaign_planner, marketing_templates


@dataclass
class MarketingData:

    customers: pd.DataFrame     # official segment assignments, full period
    summary: pd.DataFrame       # segment_summary.csv
    pairs: pd.DataFrame         # likely cancellation matches
    flags: pd.DataFrame         # per-customer review flag
    window: tuple


def load_marketing_data():

    customers = validate_customers(load_customers())
    pairs = load_reviewed_transactions().pairs

    return MarketingData(
        customers=customers,
        summary=load_segments(),
        pairs=pairs,
        flags=review_flags(customers, pairs),
        window=load_observation_window(),
    )


def render():

    page_header(
        "BUSINESS INTELLIGENCE",
        "Marketing Strategy",
        "Turn the four customer segments into proposed campaigns and build a "
        "reviewable target audience.",
    )

    try:
        data = load_marketing_data()
    except DataError as error:
        show_data_error(error)
        return

    start, end = data.window

    st.caption(
        f":material/history: Based on purchasing from {start:%d %b %Y} to "
        f"{end:%d %b %Y} · proposed strategies, not measured outcomes · no "
        "campaign is sent from this page"
    )

    strategy_tab, templates_tab, planner_tab = st.tabs([
        ":material/donut_small: Segment Strategies",
        ":material/library_books: Campaign Templates",
        ":material/edit_calendar: Campaign Planner",
    ])

    with strategy_tab:
        marketing_templates.render_strategies(data)

    with templates_tab:
        marketing_templates.render_templates(data)

    with planner_tab:
        campaign_planner.render(data)

"""Segment strategy overview and the four campaign templates."""

import pandas as pd
import streamlit as st

from components.charts import render_chart, share_comparison_chart
from components.layout import card_grid, escape_markdown, panel, section_header
from components.metrics import format_currency
from components.tables import count_column, money_column, share_column
from components.theme import SEGMENT_BADGES
from services.campaign_service import (
    INDICATORS,
    TEMPLATES,
    rationale,
    segment_facts,
)
from services.customer_service import segment_overview


def render_strategies(data):

    overview = segment_overview(data.summary, data.customers, data.pairs)

    section_header(
        "Segment Strategy Overview",
        "Official segment figures and the marketing fields assigned in the "
        "segmentation analysis. Percentages are of all "
        f"{len(data.customers):,} purchasing customers or of all their gross "
        "purchase value.",
    )

    st.dataframe(
        overview,
        hide_index=True,
        column_order=[
            "Segment", "Customers", "Customer_Share", "Total_Monetary",
            "Monetary_Share", "Recency_Median", "Frequency_Median",
            "Monetary_Median", "Retention_Priority", "Marketing_Objective",
            "Marketing_Action",
        ],
        column_config={
            "Customers": count_column("Customers"),
            "Customer_Share": share_column("Customer share"),
            "Total_Monetary": money_column("Gross value"),
            "Monetary_Share": share_column("Value share"),
            "Recency_Median": count_column("Median recency (days)"),
            "Frequency_Median": count_column("Median invoices"),
            "Monetary_Median": money_column("Median monetary"),
            "Retention_Priority": "Priority (heuristic)",
            "Marketing_Objective": "Objective",
            "Marketing_Action": st.column_config.TextColumn(
                "Suggested action", width="large"
            ),
        },
    )

    with panel(
        "Where the Value Sits",
        "Share of customers against share of historical gross purchase value",
    ):
        render_chart(
            share_comparison_chart(overview), key="ms_shares", height=320
        )

    flagged = overview.set_index("Segment")["LikelyCancelledValue"]
    st.caption(
        "Segment values include purchase lines with a likely matching "
        "cancellation, for example "
        f"{format_currency(flagged.iloc[0])} in {flagged.index[0]}. "
        "The Campaign Planner flags the customers concerned."
    )

    st.info(
        "Retention priority is a heuristic ranking from the segmentation "
        "analysis. It is not a churn probability, and the actions are "
        "proposals that have not been tested in a campaign.",
        icon=":material/info:",
    )


def render_template_card(template, summary):

    facts = segment_facts(summary, template.segment)

    st.markdown(f"#### {template.icon} {template.name}")

    with st.container(horizontal=True):
        st.badge(template.segment, color=SEGMENT_BADGES[template.segment])
        st.badge(f"Heuristic priority: {facts['priority']}", color="gray")
        st.badge("Proposed", icon=":material/draft:", color="gray")

    st.markdown(
        f"**Objective:** {escape_markdown(facts['objective'])} — "
        f"{escape_markdown(template.goal)}"
    )
    st.markdown(
        f"**Why this segment:** {escape_markdown(rationale(template, summary))}"
    )

    channels, actions = st.columns(2)

    with channels:
        st.markdown("**Suggested channels**")
        st.markdown("\n".join(f"- {c}" for c in template.channels))

    with actions:
        st.markdown("**Suggested actions**")
        st.markdown("\n".join(
            [f"- {escape_markdown(facts['action'])} *(analysis)*"]
            + [f"- {escape_markdown(a)}" for a in template.actions]
        ))

    st.markdown("**Suggested success indicators**")
    st.markdown("\n".join(f"- {name}" for name in template.indicators))


def render_templates(data):

    section_header(
        "Campaign Templates",
        "One proposed campaign per official segment. The objective and the "
        "first action come from the segmentation analysis; the channels, other "
        "actions and indicators are general planning guidance written for this "
        "dashboard and have not been tested on this data.",
    )

    card_grid(
        TEMPLATES,
        lambda template: render_template_card(template, data.summary),
        per_row=2,
    )

    section_header(
        "Success Indicator Definitions",
        "How each suggested indicator would be calculated after a campaign. No "
        "campaign has been run, so none has a measured value.",
    )

    st.dataframe(
        pd.DataFrame({
            "Indicator": list(INDICATORS),
            "Definition": list(INDICATORS.values()),
            "Measured value": "Not measured",
        }),
        hide_index=True,
        column_config={
            "Definition": st.column_config.TextColumn(width="large"),
        },
    )

"""Dataset description and initial data-quality issues."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.downloads import csv_download
from components.layout import panel, section_header
from components.metrics import format_count, metric_row
from components.tables import count_column, share_column
from components.theme import AMBER
from services.quality_service import field_table, overlap_facts, quality_issues


def render_overview(data):

    start, end = data.window
    total = data.final["Original transaction records"]

    section_header(
        "Original Dataset",
        "UCI Online Retail: transactions of a UK-based online retailer that "
        "mainly sells all-occasion gifts; many customers are wholesalers.",
    )

    metric_row([
        dict(label="Raw Transaction Records", value=format_count(total),
             icon=":material/table_rows:"),
        dict(label="Fields", value=format_count(len(data.missing)),
             icon=":material/view_column:"),
        dict(label="First Purchase Date", value=f"{start:%d %b %Y}",
             description="Observation period start (cleaned data).",
             icon=":material/event:"),
        dict(label="Last Purchase Date", value=f"{end:%d %b %Y}",
             description="Observation period end (cleaned data).",
             icon=":material/event_available:"),
        dict(label="Currency", value="GBP (£)",
             description="Unit prices are in pounds sterling.",
             icon=":material/currency_pound:"),
    ], per_row=5)

    st.dataframe(
        field_table(data.missing),
        hide_index=True,
        column_config={
            "Definition": st.column_config.TextColumn(width="large"),
            "Role": st.column_config.TextColumn("Role in this project",
                                                width="large"),
            "Missing_Count": count_column("Missing (raw)"),
            "Missing_Percentage": share_column("Missing %"),
        },
    )
    st.caption(
        "Definitions follow the UCI Machine Learning Repository dataset page. "
        "Missing counts are from missing_values.csv, measured on the raw file."
    )


def render_issues(data):

    issues = quality_issues(data.report)
    facts = overlap_facts(data.report, data.cleaning)

    section_header(
        "Initial Quality Issues",
        "Each issue was counted on its own over all raw records "
        "(data_quality_report.csv). One record can have several issues.",
    )

    left, right = st.columns([1.3, 1])

    with left, panel("Records Affected per Issue (raw file)"):
        ordered = issues.sort_values("Count")
        fig = go.Figure(go.Bar(
            x=ordered["Count"],
            y=ordered["Quality Issue"],
            orientation="h",
            marker_color=AMBER,
            customdata=ordered["Percentage"],
            texttemplate="%{x:,}",
            textposition="outside",
            cliponaxis=False,
            hovertemplate=(
                "%{y}: %{x:,} records (%{customdata:.2f}% of raw)"
                "<extra></extra>"
            ),
        ))
        fig.update_xaxes(range=[0, ordered["Count"].max() * 1.18])
        render_chart(fig, key="dq_issues", height=340, show_legend=False)

    with right:
        st.dataframe(
            issues,
            hide_index=True,
            column_config={
                "Count": count_column("Records"),
                "Percentage": share_column("% of raw records"),
            },
        )

    st.warning(
        "**These counts overlap and must not be added together.** For example, "
        "a cancelled invoice line normally also has a negative quantity, and "
        "a record without a CustomerID can also be a duplicate.",
        icon=":material/join_inner:",
    )

    with st.container(border=True):
        section_header(
            "Initial Counts vs. Sequential Removals", icon=":material/compare:"
        )
        st.markdown(
            f"""
- **Missing CustomerID:** {format_count(facts['missing_id_raw'])} raw records,
  but the cleaning step removed {format_count(facts['missing_id_removed'])}.
  The difference of {format_count(facts['duplicates_without_id'])} records had
  already gone as exact duplicates.
- **Non-positive unit price:** {format_count(facts['price_raw'])} raw records
  (zero or negative), but only {format_count(facts['price_removed'])} were left
  to remove; {format_count(facts['price_removed_earlier'])} had already been
  removed by the duplicate or missing-CustomerID steps.
- **Cancellations and negative quantities** were not deleted: they were kept
  in a separate file for review (see Returns & Cancellation Review).
- **Missing descriptions** did not trigger a removal step.
"""
        )

    csv_download(
        "Initial quality issues", data.report,
        "retailiq_data_quality_report.csv", key="dq_export_issues",
    )


def render(data):

    render_overview(data)
    render_issues(data)

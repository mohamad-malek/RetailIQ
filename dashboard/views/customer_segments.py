"""Segmentation overview tab. All figures describe the entire population."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart, share_comparison_chart
from components.layout import (
    card_grid,
    escape_markdown,
    panel,
    section_header,
)
from components.metrics import (
    format_compact_currency,
    format_count,
    format_currency,
    metric_row,
)
from components.tables import count_column, money_column, share_column
from components.theme import SEGMENT_BADGES, SEGMENT_COLORS
from services.customer_service import (
    HIGH_VALUE_SEGMENT,
    SEGMENTS,
    segment_overview,
)


# metric -> (axis title, logarithmic axis)
RFM_AXES = {
    "Recency": ("Days since last purchase", False),
    "Frequency": ("Purchase invoices (log scale)", True),
    "Monetary": ("Gross purchase value, £ (log scale)", True),
}


def render_kpis(data, overview):

    high_value = overview.set_index("Segment").loc[HIGH_VALUE_SEGMENT]
    total_value = overview["Total_Monetary"].sum()

    metric_row([
        dict(
            label="Purchasing Customers",
            value=format_count(len(data.customers)),
            description="All identified customers with eligible purchases.",
            icon=":material/groups:",
        ),
        dict(
            label="Customer Segments",
            value=format_count(len(overview)),
            description="K-Means clusters on log-transformed, standardised RFM.",
            icon=":material/category:",
        ),
        dict(
            label="Historical Gross Value",
            value=format_compact_currency(total_value),
            description=f"{format_currency(total_value)} across all customers.",
            icon=":material/payments:",
        ),
        dict(
            label="High-Value Segment Share",
            value=f"{high_value['Monetary_Share']:.2f}%",
            description=(
                f"Share of gross value from {HIGH_VALUE_SEGMENT}, who are "
                f"{high_value['Customer_Share']:.2f}% of customers."
            ),
            icon=":material/workspace_premium:",
        ),
    ])


def render_segment_table(overview):

    section_header(
        "Segment Profile",
        "Official segment summary. Medians describe the middle customer of "
        "each segment.",
    )

    st.dataframe(
        overview,
        hide_index=True,
        column_order=[
            "Segment", "Customers", "Customer_Share", "Total_Monetary",
            "Monetary_Share", "Recency_Median", "Frequency_Median",
            "Monetary_Median", "LikelyCancelledValue",
        ],
        column_config={
            "Customers": count_column("Customers"),
            "Customer_Share": share_column("Customer share"),
            "Total_Monetary": money_column("Gross value"),
            "Monetary_Share": share_column("Value share"),
            "Recency_Median": count_column("Median recency (days)"),
            "Frequency_Median": count_column("Median frequency"),
            "Monetary_Median": money_column("Median monetary"),
            "LikelyCancelledValue": money_column("With likely cancellation match"),
        },
    )
    st.caption(
        "The last column is the part of each segment's value on purchase lines "
        "with a likely matching cancellation. It is not removed from any total "
        "and did not change any assignment."
    )


def render_pca(data):

    with panel(
        "Customer Map (PCA)",
        "Each point is a customer. PCA compresses the three standardised RFM "
        "features for display only; it did not decide the segments.",
        icon=":material/scatter_plot:",
    ):
        fig = go.Figure()

        for segment in SEGMENTS:
            members = data.customers[data.customers["Segment"] == segment]
            fig.add_trace(go.Scattergl(
                x=members["PCA1"],
                y=members["PCA2"],
                mode="markers",
                name=segment,
                marker=dict(
                    color=SEGMENT_COLORS[segment], size=6, opacity=0.65
                ),
                customdata=members[
                    ["CustomerID", "Recency", "Frequency", "Monetary"]
                ].to_numpy(),
                hovertemplate=(
                    "<b>Customer %{customdata[0]}</b><br>"
                    "Recency: %{customdata[1]} days<br>"
                    "Frequency: %{customdata[2]} invoices<br>"
                    "Monetary: £%{customdata[3]:,.2f}"
                    f"<extra>{segment}</extra>"
                ),
            ))

        titles = ["Principal component 1", "Principal component 2"]

        if data.pca_variance:
            titles = [
                f"{title} ({share:.1%} of variance)"
                for title, share in zip(titles, data.pca_variance)
            ]

        fig.update_layout(
            xaxis_title=titles[0],
            yaxis_title=titles[1],
            legend=dict(orientation="h", y=1.1, x=0),
        )

        render_chart(fig, key="ci_pca", height=480)


def render_rfm_comparison(data):

    with panel(
        "RFM Distribution by Segment",
        "Box: middle half of customers, line: median, points: extremes.",
        icon=":material/candlestick_chart:",
    ):
        metric = st.segmented_control(
            "RFM measure",
            list(RFM_AXES),
            default="Recency",
            required=True,
            key="ci_rfm_metric",
            persist_state="session",
        )
        title, logarithmic = RFM_AXES[metric]
        fig = go.Figure()

        for segment in SEGMENTS:
            fig.add_box(
                x=data.customers.loc[
                    data.customers["Segment"] == segment, metric
                ],
                name=segment,
                orientation="h",
                marker=dict(color=SEGMENT_COLORS[segment], size=4),
            )

        fig.update_xaxes(
            title=title, type="log" if logarithmic else "linear"
        )
        fig.update_yaxes(autorange="reversed")

        render_chart(fig, key="ci_rfm_box", height=360, show_legend=False)


def render_strategies(overview):

    section_header(
        "Retention Priorities and Suggested Actions",
        "Priorities and actions are heuristic, segment-level proposals. They "
        "are not churn predictions and have not been tested in a campaign.",
    )

    def card(row):
        with st.container(horizontal=True):
            st.badge(row.Segment, color=SEGMENT_BADGES[row.Segment])
            st.badge(f"Heuristic priority: {row.Retention_Priority}", color="gray")

        st.markdown(
            f"**{row.Customers:,}** customers · "
            f"**{row.Monetary_Share:.1f}%** of gross value"
        )
        st.caption(
            f"Median: {row.Recency_Median:,.0f} days since last purchase · "
            f"{row.Frequency_Median:,.0f} "
            f"{'invoice' if row.Frequency_Median == 1 else 'invoices'} · "
            f"£{row.Monetary_Median:,.2f}"
        )
        st.markdown(
            f"**Objective:** {escape_markdown(row.Marketing_Objective)}"
        )
        st.markdown(
            f"**Proposed action:** {escape_markdown(row.Marketing_Action)}"
        )

    card_grid(list(overview.itertuples()), card, per_row=2)


def render(data):

    overview = segment_overview(
        data.summary, data.customers, data.review.pairs
    )

    st.caption(":material/public: All figures on this tab: entire population.")
    render_kpis(data, overview)

    with panel(
        "Segment Population vs. Purchase Value",
        "Share of all customers against share of all gross purchase value",
    ):
        render_chart(
            share_comparison_chart(overview), key="ci_shares", height=340
        )

    render_segment_table(overview)
    render_pca(data)
    render_rfm_comparison(data)
    render_strategies(overview)

    st.info(
        "A segment name summarises how a group of customers tended to behave "
        "during the observation period. It does not guarantee anything about "
        "an individual customer or about future behaviour. Four clusters were "
        "chosen in the analysis for interpretability and stability.",
        icon=":material/info:",
    )

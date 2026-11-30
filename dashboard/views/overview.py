"""Executive Overview: headline results from the analytical exports."""

import pandas as pd
import plotly.express as px
import streamlit as st

from components.charts import (
    monthly_bar_chart,
    render_chart,
    share_comparison_chart,
)
from components.layout import (
    escape_markdown,
    page_header,
    panel,
    section_header,
    show_data_error,
)
from components.metrics import (
    format_compact_currency,
    format_count,
    format_currency,
    metric_row,
)
from components.tables import count_column, share_column
from components.theme import SEGMENT_COLORS
from services.customer_service import PRIORITY_ORDER
from services.data_service import (
    DataError,
    load_business_kpis,
    load_model_results,
    load_observation_window,
    load_predictions,
    load_segments,
    load_table,
)
from services.purchase_service import month_coverage


def load_overview_data():

    monthly = load_table("monthly_sales.csv").sort_values("Month")
    window = load_observation_window()

    coverage = month_coverage(monthly["Month"], *window, window)

    cleaning = load_table("cleaning_summary.csv").set_index("Step")

    if "Remove missing CustomerID" not in cleaning.index:
        raise DataError(
            "cleaning_summary.csv has no 'Remove missing CustomerID' step."
        )

    return {
        "kpis": load_business_kpis(),
        "monthly": monthly.merge(coverage, on="Month", how="left"),
        "segments": load_segments(),
        "models": load_model_results(),
        "sensitivity": load_table("prediction_sensitivity.csv"),
        "test_customers": len(load_predictions()),
        "anonymous_rows": int(
            cleaning.loc["Remove missing CustomerID", "Removed"]
        ),
        "window": window,
    }


def render_kpis(kpis):

    metric_row([
        dict(
            label="Gross Purchase Value",
            value=format_compact_currency(kpis["Gross Purchase Value (GBP)"]),
            description=(
                f"{format_currency(kpis['Gross Purchase Value (GBP)'])} of "
                "eligible product purchases. Not net revenue or profit."
            ),
            icon=":material/payments:",
        ),
        dict(
            label="Purchasing Customers",
            value=format_count(kpis["Total Customers"]),
            description="Distinct identified customers with eligible purchases.",
            icon=":material/groups:",
        ),
        dict(
            label="Purchase Invoices",
            value=format_count(kpis["Total Purchase Orders"]),
            description="Distinct eligible purchase invoices.",
            icon=":material/receipt_long:",
        ),
        dict(
            label="Average Order Value",
            value=format_currency(kpis["Average Order Value (GBP)"]),
            description="Gross purchase value divided by purchase invoices.",
            icon=":material/shopping_bag:",
        ),
    ])


def render_trend(monthly):

    with panel(
        "Monthly Purchase Trend",
        "Gross product purchase value per month",
    ):
        fig = monthly_bar_chart(
            monthly, "Sales", "Gross purchase value",
            value_format=",.2f", prefix="£",
        )
        render_chart(fig, key="overview_monthly", height=340, show_legend=False)

        partial = monthly[monthly["Partial"]]

        for row in partial.itertuples():
            month = pd.Period(row.Month, freq="M").strftime("%B %Y")
            st.caption(
                f"Hatched bar: {month} is incomplete "
                f"({row.DaysCovered} of {row.DaysInMonth} days)."
            )


def render_segment_value(segments):

    with panel(
        "Segment Contribution", "Share of historical gross purchase value"
    ):
        fig = px.pie(
            segments,
            names="Segment",
            values="Total_Monetary",
            hole=0.62,
            color="Segment",
            color_discrete_map=SEGMENT_COLORS,
        )
        fig.update_traces(
            textinfo="percent",
            hovertemplate=(
                "%{label}<br>Purchase value: £%{value:,.2f}"
                "<br>Share: %{percent}<extra></extra>"
            ),
        )
        fig.update_layout(legend=dict(orientation="h", y=-0.05))

        render_chart(fig, key="overview_segments", height=340)

        st.caption(f"{len(segments)} K-Means segments based on RFM features.")


def render_share_comparison(segments):

    with panel(
        "Customer Share vs. Purchase-Value Share",
        "How large each segment is compared with what it contributes",
    ):
        fig = share_comparison_chart(segments)
        render_chart(fig, key="overview_concentration", height=360)


def render_retention_card(segments):

    top = segments.loc[segments["Total_Monetary"].idxmax()]

    with st.container(border=True, height="stretch"):
        st.badge(
            "Retention opportunity", icon=":material/loyalty:", color="green"
        )
        st.subheader(escape_markdown(top["Segment"]), anchor=False)
        st.markdown(
            f"**{top['Customer_Share']:.2f}%** of customers contribute "
            f"**{top['Monetary_Share']:.2f}%** of historical gross purchase "
            "value."
        )
        st.caption(
            f"Heuristic retention priority: {top['Retention_Priority']}. Not a "
            "churn prediction."
        )
        st.markdown(
            "**Proposed action:** "
            f"{escape_markdown(top['Marketing_Action'])}."
        )


def render_model_card(data):

    models = data["models"]
    best = models.loc[models["MAE"].idxmin()]

    with st.container(border=True, height="stretch"):
        st.badge(
            "Predictive intelligence",
            icon=":material/psychology:",
            color="primary",
        )
        st.subheader(escape_markdown(best["Model"]), anchor=False)
        st.caption(
            "Best observed model by test MAE · historical 2011 test cohort · "
            f"90-day gross purchase value · "
            f"{format_count(data['test_customers'])} customers"
        )

        columns = st.columns(3)
        columns[0].metric("Test MAE", format_currency(best["MAE"]))
        columns[1].metric("Test RMSE", format_currency(best["RMSE"]))
        columns[2].metric("Test R²", f"{best['R2']:.3f}")

        sensitivity = data["sensitivity"]
        row = sensitivity[sensitivity["Model"] == best["Model"]]

        if not row.empty:
            excluded = data["test_customers"] - int(row["Customers"].iloc[0])
            st.caption(
                ":material/warning: Sensitive to extreme values: excluding "
                f"the {excluded} customers with the highest future value, R² "
                f"is {row['R2'].iloc[0]:.3f}."
            )


def render_segment_strategies(segments):

    section_header(
        "Proposed Segment Strategies",
        "Recommendations from the segmentation analysis. They have not been "
        "tested in a campaign.",
    )

    table = segments.assign(
        Priority=pd.Categorical(
            segments["Retention_Priority"], PRIORITY_ORDER, ordered=True
        )
    ).sort_values("Priority")

    st.dataframe(
        table[[
            "Segment", "Retention_Priority", "Customers", "Monetary_Share",
            "Marketing_Objective", "Marketing_Action",
        ]],
        hide_index=True,
        column_config={
            "Retention_Priority": "Priority (heuristic)",
            "Customers": count_column("Customers"),
            "Monetary_Share": share_column("Value share", decimals=1),
            "Marketing_Objective": "Objective",
            "Marketing_Action": st.column_config.TextColumn(
                "Proposed action", width="large"
            ),
        },
    )


def render_disclosures(data):

    start, end = data["window"]

    with st.container(border=True):
        section_header(
            "Data Scope and Interpretation", icon=":material/info:"
        )
        st.markdown(
            f"""
- **Historical data:** {start:%d %B %Y} to {end:%d %B %Y}. It does not
  describe current performance.
- **Identified customers only:** {format_count(data['anonymous_rows'])}
  transaction rows without a CustomerID were excluded during cleaning.
- **{end:%B %Y} is incomplete:** the data ends on {end:%d %B %Y}.
- **Gross purchase value** is not net revenue or profit.
- **No return adjustment:** gross purchases are not reduced by subsequent
  returns or cancellations.
- **Large purchases with a likely matching cancellation** remain in the
  totals and may affect customer, segment and product rankings. The match is
  inferred, not confirmed; Purchase Analytics and the Data Quality Center flag
  these cases.
- **Marketing recommendations** are proposed strategies, not proven outcomes.
"""
        )


def render():

    page_header(
        "BUSINESS INTELLIGENCE",
        "Executive Overview",
        "Customer value, purchasing trends and strategic opportunities at "
        "a glance.",
    )

    try:
        data = load_overview_data()
    except DataError as error:
        show_data_error(error)
        return

    start, end = data["window"]

    st.caption(
        f":material/history: Historical data · {start:%d %b %Y} – "
        f"{end:%d %b %Y} · identified customers only · gross values, not "
        "net revenue or profit"
    )

    render_kpis(data["kpis"])

    left, right = st.columns([1.7, 1])

    with left:
        render_trend(data["monthly"])

    with right:
        render_segment_value(data["segments"])

    render_share_comparison(data["segments"])

    section_header("Strategic Marketing Insights")

    left, right = st.columns(2)

    with left:
        render_retention_card(data["segments"])

    with right:
        render_model_card(data)

    render_segment_strategies(data["segments"])
    render_disclosures(data)

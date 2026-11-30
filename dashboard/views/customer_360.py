"""Customer 360 tab: one customer's history, review flags and suggestions."""

import pandas as pd
import streamlit as st

from components.charts import monthly_bar_chart, render_chart
from components.downloads import csv_download
from components.layout import (
    empty_state,
    escape_markdown,
    panel,
    section_header,
)
from components.metrics import (
    format_count,
    format_currency,
    format_days,
    metric_row,
)
from components.review import matching_method
from components.tables import (
    count_column,
    date_column,
    money_column,
)
from components.theme import SEGMENT_BADGES
from services.cancellation_service import REVIEW_COLUMN
from services.customer_service import (
    build_profile,
    profile_export,
    review_candidates,
    review_notice,
)
from services.prediction_service import (
    MODEL_COLUMNS,
    TARGET,
    historical_record,
)


CUSTOMER_KEY = "c360_customer"

TRANSACTION_COLUMNS = [
    "InvoiceNo", "InvoiceDate", "StockCode", "Description", "Quantity",
    "UnitPrice", "TotalPrice", "Country", REVIEW_COLUMN,
]

# Downloaded files must identify the customer on every row.
EXPORT_COLUMNS = ["CustomerID", *TRANSACTION_COLUMNS]


def transaction_config():

    return {
        "InvoiceNo": "Invoice",
        "InvoiceDate": date_column("Date"),
        "Quantity": count_column("Quantity"),
        "UnitPrice": money_column("Unit price"),
        "TotalPrice": money_column("Line value"),
        REVIEW_COLUMN: "Cancellation review",
    }


def select_customer(data):

    customer_id = st.selectbox(
        "Customer ID",
        sorted(data.customers["CustomerID"]),
        index=None,
        placeholder="Type or choose a Customer ID",
        filter_mode="contains",
        key=CUSTOMER_KEY,
        persist_state="session",
    )

    candidates = review_candidates(data.customers, data.review.pairs)

    with st.expander(
        f"Customers with large likely-cancelled lines ({len(candidates)})",
        icon=":material/flag:",
    ):
        st.dataframe(
            candidates,
            hide_index=True,
            column_config={
                "CustomerID": "Customer ID",
                "Monetary": money_column("Historical gross value"),
                "Lines": count_column("Large lines flagged"),
                "FlaggedValue": money_column("Flagged value"),
                "FlaggedSharePct": st.column_config.NumberColumn(
                    "Share of customer value", format="%.1f%%"
                ),
            },
        )

    return customer_id


def render_header(profile):

    record = profile.record

    section_header(f"Customer {profile.customer_id}")

    with st.container(horizontal=True):
        st.badge(record["Segment"], color=SEGMENT_BADGES[record["Segment"]])
        st.badge(f"Heuristic priority: {record['Retention_Priority']}", color="gray")
        st.badge(", ".join(profile.countries), color="gray",
                 icon=":material/public:")

    notice = review_notice(profile)

    if notice:
        level, message = notice
        message = escape_markdown(message)

        if level == "warning":
            st.warning(message, icon=":material/flag:")
        elif level == "info":
            st.info(message, icon=":material/help:")
        else:
            st.caption(f":material/flag: {message}")


def render_values(data, profile):

    record = profile.record

    st.caption(
        f"Full-period values used for segmentation, recency measured at "
        f"{data.reference_date:%d %b %Y}. They are not prediction inputs."
    )

    metric_row(
        [
            dict(
                label="Recency",
                value=format_days(record["Recency"]),
                description="Days since the latest purchase.",
            ),
            dict(
                label="Frequency (Invoices)",
                value=format_count(profile.invoices),
                description="Distinct eligible purchase invoices.",
            ),
            dict(
                label="Monetary (Gross Value)",
                value=format_currency(profile.gross_value),
                description="Gross purchase value. Not net revenue or profit.",
            ),
            dict(
                label="Average Value per Invoice",
                value=format_currency(profile.value_per_invoice),
            ),
            dict(
                label="First Purchase",
                value=f"{profile.first_purchase:%d %b %Y}",
                description="First eligible purchase in the data.",
            ),
            dict(
                label="Last Purchase",
                value=f"{profile.last_purchase:%d %b %Y}",
            ),
        ],
        per_row=3,
    )


def render_marketing(profile):

    record = profile.record

    with st.container(border=True):
        section_header(
            "Segment-Level Suggestion",
            "A heuristic for the whole segment, not a prediction or a measured "
            "campaign result.",
            icon=":material/campaign:",
        )
        st.markdown(
            f"**Marketing objective:** "
            f"{escape_markdown(record['Marketing_Objective'])}  \n"
            f"**Suggested action (proposed):** "
            f"{escape_markdown(record['Marketing_Action'])}  \n"
            f"**Retention priority (heuristic):** "
            f"{escape_markdown(record['Retention_Priority'])}"
        )

        notice = review_notice(profile)

        if notice and notice[0] == "warning":
            st.caption(
                ":material/warning: Review the flagged purchases before "
                "applying this suggestion to this customer."
            )


def render_activity(profile):

    with panel("Monthly Gross Purchase Value"):
        fig = monthly_bar_chart(
            profile.monthly, "GrossValue", "Gross purchase value",
            value_format=",.2f", prefix="£",
            flagged_column="LikelyCancelled",
        )
        render_chart(fig, key="c360_monthly", height=320)
        st.caption(
            "Each full bar is the official gross value. Amber: lines with a "
            "likely matching cancellation. Hatched: partial month."
        )

    section_header(
        "Frequently Purchased Products",
        "Ten products found on the most invoices of this customer",
    )
    st.dataframe(
        profile.products.head(10),
        hide_index=True,
        column_order=[
            "StockCode", "Description", "Invoices", "Units", "GrossValue",
            "LikelyCancelledValue",
        ],
        column_config={
            "Invoices": count_column("Invoices"),
            "Units": count_column("Units"),
            "GrossValue": money_column("Gross value"),
            "LikelyCancelledValue": money_column("With likely cancellation match"),
        },
    )


def render_transactions(profile):

    section_header(
        "Purchase History",
        f"{len(profile.purchases):,} eligible purchase lines",
    )
    st.dataframe(
        profile.purchases[TRANSACTION_COLUMNS],
        hide_index=True,
        height=360,
        column_config=transaction_config(),
    )

    section_header(
        "Negative Transaction History",
        "Cancellation and return lines. Not subtracted from purchases. "
        "“Likely match” and “Ambiguous” are inferences; “No match” means no "
        "earlier identical purchase was found.",
    )

    if profile.negatives.empty:
        st.caption("No negative transaction lines for this customer.")
        return

    st.dataframe(
        profile.negatives[TRANSACTION_COLUMNS],
        hide_index=True,
        column_config=transaction_config(),
    )

    if not profile.pairs.empty:
        with st.expander(
            f"Likely matched pairs ({len(profile.pairs)})",
            icon=":material/link:",
        ):
            st.dataframe(
                profile.pairs,
                hide_index=True,
                column_order=[
                    "StockCode", "Description", "Quantity", "Value",
                    "PurchaseInvoice", "PurchaseDate", "CancellationInvoice",
                    "CancellationDate", "LagDays",
                ],
                column_config={
                    "Value": money_column("Value"),
                    "PurchaseDate": date_column("Purchased"),
                    "CancellationDate": date_column("Cancelled"),
                    "LagDays": count_column("Lag (days)"),
                },
            )


def render_prediction_record(data, profile):
    """Stored test-period features and predictions; never full-period RFM."""

    with st.container(border=True):
        section_header(
            "Historical Prediction Test Record",
            "A separate 180-day view used to test the models. It is not the "
            "full-period RFM above and not a forecast of current behaviour.",
            icon=":material/history:",
        )

        window = data.test_window

        if window is None:
            st.caption(
                "Unavailable: the prediction model artifact could not be "
                "loaded."
            )
            return

        record = historical_record(
            profile.customer_id, data.test_predictions
        )
        last_history_day = window["Cutoff"] - pd.Timedelta(days=1)
        last_target_day = window["TargetEnd"] - pd.Timedelta(days=1)

        if record is None:
            st.caption(
                f"Not part of the test cohort: no eligible purchase from "
                f"{window['HistoryStart']:%d %b %Y} to "
                f"{last_history_day:%d %b %Y}. Full-period values are not used "
                "as a substitute."
            )
            return

        st.markdown(
            f"**Inputs:** {window['HistoryStart']:%d %b %Y} to "
            f"{last_history_day:%d %b %Y} · **cutoff "
            f"{window['Cutoff']:%d %b %Y}** · **outcome:** "
            f"{window['Cutoff']:%d %b %Y} to {last_target_day:%d %b %Y}"
        )

        metric_row(
            [
                dict(label="180-Day Recency",
                     value=format_days(record["Recency"])),
                dict(label="180-Day Frequency",
                     value=format_count(record["Frequency"])),
                dict(label="180-Day Monetary",
                     value=format_currency(record["Monetary"])),
                dict(label="Actual Next-90-Day Value",
                     value=format_currency(record[TARGET])),
            ],
            per_row=4,
        )

        st.dataframe(
            pd.DataFrame({
                "Model": list(MODEL_COLUMNS),
                "Predicted": [record[c] for c in MODEL_COLUMNS.values()],
                "Error": [
                    record[c] - record[TARGET] for c in MODEL_COLUMNS.values()
                ],
            }),
            hide_index=True,
            column_config={
                "Predicted": money_column("Stored prediction"),
                "Error": money_column("Predicted − actual"),
            },
        )


def render_exports(profile):

    section_header("Download This Customer")

    customer_id = profile.customer_id

    for title, stem, table in [
        ("Profile summary", "profile", profile_export(profile)),
        ("Purchase history", "purchases",
         profile.purchases[EXPORT_COLUMNS]),
        ("Negative transaction history", "negative_lines",
         profile.negatives[EXPORT_COLUMNS]),
    ]:
        csv_download(
            title,
            table,
            f"retailiq_customer_{customer_id}_{stem}.csv",
            key=f"c360_export_{stem}",
        )


def render(data):

    customer_id = select_customer(data)

    if customer_id is None:
        empty_state("Choose a Customer ID to open the 360 profile.")
        return

    profile = build_profile(
        customer_id, data.customers, data.review, data.catalog, data.window
    )

    render_header(profile)
    render_values(data, profile)
    render_marketing(profile)
    render_activity(profile)
    render_transactions(profile)
    matching_method()
    render_prediction_record(data, profile)
    render_exports(profile)

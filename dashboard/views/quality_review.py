"""Returns, cancellations and the cancellation review."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import monthly_bar_chart, render_chart
from components.downloads import csv_download
from components.filters import reset_button, widget_key
from components.layout import empty_state, panel, section_header
from components.metrics import (
    format_count,
    format_currency,
    metric_row,
)
from components.review import matching_method
from components.tables import count_column, date_column, money_column
from components.theme import AMBER, NEGATIVE, NEUTRAL
from services.cancellation_service import (
    EXCEPTIONAL_LINE_VALUE,
    REVIEW_COLUMN,
    STATUSES,
)
from services.purchase_service import monthly_negative
from services.quality_service import (
    NegativeFilters,
    filter_negatives,
    line_value_percentiles,
    negative_facts,
    status_by_side,
    threshold_context,
)


SCOPE = "dq"
STATUS_COLORS = [AMBER, NEUTRAL, NEGATIVE]

NEGATIVE_COLUMNS = [
    "InvoiceNo", "InvoiceDate", "CustomerID", "Country", "StockCode",
    "Description", "Quantity", "UnitPrice", "TotalPrice", REVIEW_COLUMN,
]


def render_overview(data):

    facts = negative_facts(data.review.negatives)
    start, end = data.window

    section_header(
        "Returns and Cancellations",
        "Lines with a cancellation invoice or a negative quantity, kept "
        "separately in returns_cancellations.csv. They are not subtracted "
        "from gross purchase value.",
    )

    metric_row([
        dict(label="Negative Lines", value=format_count(facts["lines"]),
             icon=":material/assignment_return:"),
        dict(label="Absolute Value", value=format_currency(facts["value"]),
             icon=":material/money_off:"),
        dict(label="Cancellation Invoices",
             value=format_count(facts["invoices"]),
             icon=":material/receipt:"),
        dict(label="Customers", value=format_count(facts["customers"]),
             icon=":material/groups:"),
    ])

    st.caption(
        f"{facts['cancellation_prefix']:,} of the {facts['lines']:,} lines "
        f"have a \"C\" invoice number and {facts['negative_quantity']:,} have "
        "a negative quantity. The data does not say whether a line is a "
        "return of delivered goods or a cancelled order."
    )

    monthly = monthly_negative(
        data.review.negatives, start, end, data.window
    )

    with panel(
        "Monthly Absolute Negative Value",
        "Hatched bars are partial months. December 2011 contains one very "
        "large cancellation.",
    ):
        render_chart(
            monthly_bar_chart(
                monthly, "AbsoluteValue", "Absolute negative value",
                prefix="£", color=NEGATIVE,
            ),
            key="dq_monthly_negative", height=320, show_legend=False,
        )


def render_status(data):

    table = status_by_side(data.review.purchases, data.review.negatives)

    section_header(
        "Cancellation Review Status",
        "Every negative line and every purchase line has one status. Counts "
        "and values per status do not overlap.",
    )

    left, right = st.columns([1.3, 1])

    with left:
        st.dataframe(
            table,
            hide_index=True,
            column_config={
                "NegativeLines": count_column("Negative lines"),
                "NegativeValue": money_column("Negative value (absolute)"),
                "PurchaseLines": count_column("Purchase lines"),
                "PurchaseValue": money_column("Purchase value"),
            },
        )
        st.caption(
            "A likely match pairs exactly one negative line with exactly one "
            "purchase line, so both columns have the same number of likely "
            "matches. Ambiguous counts differ because one line can have "
            "several candidates."
        )

    with right, panel("Negative Value by Status"):
        fig = go.Figure(go.Bar(
            x=table["Status"], y=table["NegativeValue"],
            marker_color=STATUS_COLORS,
            customdata=table["NegativeLines"],
            hovertemplate=(
                "%{x}: £%{y:,.2f}<br>%{customdata:,} lines<extra></extra>"
            ),
        ))
        fig.update_yaxes(tickprefix="£")
        render_chart(fig, key="dq_status", height=260, show_legend=False)

    matching_method()

    with st.container(border=True):
        section_header(
            "Why a Likely Match Is Not a Return Reconciliation",
            icon=":material/gpp_maybe:",
        )
        st.markdown(
            """
- The dataset has **no field linking** a cancellation to the purchase it
  reverses. Matching on customer, product, price and quantity can pair lines
  that are unrelated.
- **Partial and split returns** (returning 3 of 10 units, or 10 units in two
  steps) are never matched, so "No match" does not mean "not returned".
- **Purchases before December 2010** cannot be seen, so their returns stay
  unmatched.
- A real reconciliation would need order or return identifiers from the
  retailer's systems. The review is therefore used **only to flag lines for
  human review**: no official total, segment or model is changed by it.
"""
        )


def render_threshold(data):

    purchases = data.review.purchases
    pairs = data.review.pairs
    percentiles = line_value_percentiles(purchases)

    section_header(
        "Exceptional Transaction Review",
        "Large purchase lines with a likely matching cancellation. Choose a "
        "threshold to see what it would select.",
    )

    threshold = st.number_input(
        "Exceptional line threshold (£)",
        min_value=1.0,
        value=EXCEPTIONAL_LINE_VALUE,
        step=250.0,
        format="%.2f",
        key="dq_threshold",
        persist_state="session",
        help=(
            f"The dashboard default is {format_currency(EXCEPTIONAL_LINE_VALUE)}"
            " (EXCEPTIONAL_LINE_VALUE in cancellation_service.py). Changing it "
            "here only affects this table."
        ),
    )

    context = threshold_context(purchases, pairs, threshold)

    metric_row([
        dict(label="Lines Below Threshold",
             value=f"{context['share_below']:.2f}%",
             description="Share of all eligible purchase lines."),
        dict(label="Likely Matches ≥ Threshold",
             value=format_count(context["likely_lines"]),
             icon=":material/flag:"),
        dict(label="Their Gross Value",
             value=format_currency(context["likely_value"]),
             description=(
                 f"{context['likely_share_of_gross']:.2f}% of all gross "
                 "purchase value."
             )),
        dict(label="Customers Concerned",
             value=format_count(context["likely_customers"])),
    ])

    st.caption(
        f"Purchase line values: median {format_currency(percentiles[0.5])}, "
        f"90th percentile {format_currency(percentiles[0.9])}, 99th "
        f"{format_currency(percentiles[0.99])}, 99.9th "
        f"{format_currency(percentiles[0.999])}. "
        f"{context['ambiguous_lines']:,} line(s) at or above the threshold "
        "have only ambiguous candidates and are not listed."
    )

    st.info(
        f"**The {format_currency(EXCEPTIONAL_LINE_VALUE)} threshold is an "
        "operational heuristic, not a statistical rule.** It was chosen "
        "because almost all purchase lines are far smaller, so lines above it "
        "are unusual enough to check by hand. A different business could "
        "choose another value; the setting is configurable in the code.",
        icon=":material/tune:",
    )

    large = pairs[pairs["Value"] >= threshold]

    if large.empty:
        empty_state("No likely-matched purchase line reaches this threshold.")
        return

    st.dataframe(
        large,
        hide_index=True,
        column_config={
            "CustomerID": "Customer ID",
            "UnitPrice": st.column_config.NumberColumn(
                "Unit price", format="£%.4f"
            ),
            "Value": money_column("Purchase value"),
            "PurchaseDate": date_column("Purchased"),
            "CancellationDate": date_column("Cancelled"),
            "LagDays": count_column("Lag (days)"),
        },
    )

    csv_download(
        "Exceptional likely-matched lines", large,
        f"retailiq_exceptional_lines_{threshold:.0f}gbp.csv",
        key="dq_export_exceptional",
    )


def render_negative_explorer(data):

    negatives = data.review.negatives

    section_header(
        "Negative Line Explorer",
        "Search the separated negative lines by review status, customer, "
        "invoice and size.",
    )

    with st.container(border=True):
        status_box, id_box, invoice_box, value_box, reset_box = st.columns(
            [1.6, 1, 1, 1, 1], vertical_alignment="bottom"
        )
        statuses = status_box.multiselect(
            "Review status", STATUSES, placeholder="All statuses",
            key=widget_key(SCOPE, "statuses"), persist_state="session",
        )
        id_query = id_box.text_input(
            "Customer ID contains", placeholder="e.g. 1234",
            key=widget_key(SCOPE, "id"), persist_state="session",
        )
        invoice_query = invoice_box.text_input(
            "Invoice contains", placeholder="e.g. C5814",
            key=widget_key(SCOPE, "invoice"), persist_state="session",
        )
        min_value = value_box.number_input(
            "Minimum absolute value £", min_value=0.0, value=None, step=10.0,
            placeholder="Any", format="%.2f",
            key=widget_key(SCOPE, "min_value"), persist_state="session",
        )

        filters = NegativeFilters(
            statuses=tuple(statuses),
            id_query=id_query,
            invoice_query=invoice_query,
            min_value=min_value,
        )

        with reset_box:
            reset_button(SCOPE, changed=filters != NegativeFilters())

    selected = filter_negatives(negatives, filters).sort_values(
        ["InvoiceDate", "InvoiceNo", "StockCode"]
    )

    st.caption(
        f"{len(selected):,} of {len(negatives):,} negative lines · absolute "
        f"value {format_currency(-selected['TotalPrice'].sum())}"
    )

    if selected.empty:
        empty_state(
            "No negative lines match these filters. Widen them or use Reset "
            "filters."
        )
        return

    st.dataframe(
        selected[NEGATIVE_COLUMNS],
        hide_index=True,
        height=360,
        column_config={
            "InvoiceDate": date_column("Date"),
            "CustomerID": "Customer ID",
            "UnitPrice": st.column_config.NumberColumn(
                "Unit price", format="£%.4f"
            ),
            "TotalPrice": money_column("Line value"),
            REVIEW_COLUMN: "Review status",
        },
    )

    suffix = "" if filters == NegativeFilters() else "_filtered"

    csv_download(
        "Negative lines with review status", selected[NEGATIVE_COLUMNS],
        f"retailiq_negative_lines_reviewed{suffix}.csv",
        key="dq_export_negatives",
    )


def render(data):

    render_overview(data)
    render_status(data)
    render_threshold(data)
    render_negative_explorer(data)

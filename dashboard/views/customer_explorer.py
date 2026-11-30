"""Interactive customer explorer tab."""

import streamlit as st

from components.downloads import csv_download
from components.filters import range_inputs, reset_button, widget_key
from components.layout import empty_state, section_header
from components.metrics import (
    format_count,
    format_currency,
    metric_row,
)
from components.tables import count_column, money_column, share_column
from services.customer_service import (
    PRIORITY_ORDER,
    SEGMENTS,
    SORT_OPTIONS,
    CustomerFilters,
    filter_customers,
    segment_breakdown,
    selection_summary,
    sort_customers,
)
from services.filtering import range_errors


SCOPE = "ce"

DEFAULT_SORT = "Historical gross value"

TABLE_COLUMNS = [
    "CustomerID", "Segment", "Retention_Priority", "Recency", "Frequency",
    "Monetary", "Marketing_Objective", "Marketing_Action",
]

# Export names state the time basis of the RFM values.
EXPORT_NAMES = {
    "Recency": "Recency_FullPeriodDays",
    "Frequency": "Frequency_FullPeriodInvoices",
    "Monetary": "Monetary_FullPeriodGrossGBP",
    "Retention_Priority": "RetentionPriority_Heuristic",
    "Marketing_Action": "SuggestedAction_Proposed",
    "Marketing_Objective": "MarketingObjective",
}


def render_filters():
    """Return (filters, sort column, ascending)."""

    with st.container(border=True):
        segment_box, priority_box, id_box = st.columns([2, 1.4, 1])

        segments = segment_box.multiselect(
            "Segments", SEGMENTS, placeholder="All segments",
            key=widget_key(SCOPE, "segments"), persist_state="session",
        )
        priorities = priority_box.multiselect(
            "Retention priority (heuristic)", PRIORITY_ORDER,
            placeholder="All priorities",
            key=widget_key(SCOPE, "priorities"), persist_state="session",
        )
        id_query = id_box.text_input(
            "Customer ID contains", placeholder="e.g. 1234",
            key=widget_key(SCOPE, "id"), persist_state="session",
        )

        recency_box, frequency_box, monetary_box = st.columns(3)

        recency = range_inputs(
            recency_box, SCOPE, "recency", "Recency (days)", 1
        )
        frequency = range_inputs(
            frequency_box, SCOPE, "frequency", "Frequency", 1
        )
        monetary = range_inputs(
            monetary_box, SCOPE, "monetary", "Monetary £", 100.0, "%.2f"
        )

        sort_box, order_box, reset_box = st.columns(
            [2, 1, 1], vertical_alignment="bottom"
        )
        sort_label = sort_box.selectbox(
            "Sort by", list(SORT_OPTIONS),
            key=widget_key(SCOPE, "sort"), persist_state="session",
        )
        ascending = order_box.toggle(
            "Ascending", key=widget_key(SCOPE, "ascending"),
            persist_state="session",
            help="For retention priority, ascending starts at Very High.",
        )

        filters = CustomerFilters(
            segments=tuple(segments),
            priorities=tuple(priorities),
            id_query=id_query,
            recency=recency,
            frequency=frequency,
            monetary=monetary,
        )

        with reset_box:
            reset_button(
                SCOPE,
                changed=(
                    filters != CustomerFilters()
                    or sort_label != DEFAULT_SORT
                    or ascending
                ),
            )

    return filters, SORT_OPTIONS[sort_label], ascending


def render_summary(summary, population):

    section_header(
        "Selected Customers",
        f"These figures describe the current selection. Percentages are of "
        f"all {population:,} purchasing customers or of all their gross value.",
    )

    def median(key, pattern):
        value = summary[key]
        return "—" if value is None else pattern.format(value)

    metric_row(
        [
            dict(
                label="Customers Selected",
                value=format_count(summary["customers"]),
                description=(
                    f"{summary['customer_share']:.2f}% of all "
                    f"{population:,} customers."
                ),
            ),
            dict(
                label="Selected Gross Value",
                value=format_currency(summary["value"]),
                description=(
                    f"{summary['value_share']:.2f}% of all historical gross "
                    "purchase value."
                ),
            ),
        ],
        per_row=2,
    )
    metric_row(
        [
            dict(
                label="Median Recency",
                value=median("median_recency", "{:,.1f} days"),
            ),
            dict(
                label="Median Frequency",
                value=median("median_frequency", "{:,.1f}"),
            ),
            dict(
                label="Median Monetary",
                value=median("median_monetary", "£{:,.2f}"),
            ),
        ],
        per_row=3,
    )

    st.caption(
        f"Selection: {summary['customer_share']:.2f}% of all customers and "
        f"{summary['value_share']:.2f}% of all gross purchase value."
    )


def render(data):

    filters, sort_column, ascending = render_filters()

    errors = range_errors({
        "Recency": filters.recency,
        "Frequency": filters.frequency,
        "Monetary": filters.monetary,
    })

    if errors:
        for message in errors:
            st.error(message, icon=":material/error:")
        return

    selected = sort_customers(
        filter_customers(data.customers, filters), sort_column, ascending
    )

    render_summary(
        selection_summary(selected, data.customers), len(data.customers)
    )

    if selected.empty:
        empty_state(
            "No customers match these filters. Widen them or use Reset filters."
        )
        return

    st.dataframe(
        segment_breakdown(selected, data.customers),
        hide_index=True,
        column_config={
            "Selected": count_column("Selected customers"),
            "ShareOfSelectionPct": share_column("Share of selected customers"),
            "SegmentTotal": count_column("All customers in segment"),
            "ShareOfSegmentPct": share_column("Share of that segment"),
            "SelectedValue": money_column("Selected gross value"),
        },
    )

    section_header(
        "Customer List",
        "Full-period RFM values. Segment assignments are the original ones and "
        "do not change with filtering.",
    )

    table = selected[TABLE_COLUMNS]

    st.dataframe(
        table,
        hide_index=True,
        height=420,
        column_config={
            "CustomerID": "Customer ID",
            "Retention_Priority": "Priority (heuristic)",
            "Recency": count_column("Recency (days)"),
            "Frequency": count_column("Frequency (invoices)"),
            "Monetary": money_column("Monetary (gross)"),
            "Marketing_Objective": "Objective",
            "Marketing_Action": st.column_config.TextColumn(
                "Suggested action", width="large"
            ),
        },
    )

    suffix = "" if filters == CustomerFilters() else "_filtered"

    csv_download(
        "Selected customers",
        table.rename(columns=EXPORT_NAMES),
        f"retailiq_customers_full_period{suffix}.csv",
        key="ce_export",
    )

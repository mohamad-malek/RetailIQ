"""Cleaning pipeline: waterfall, stages, reconciliation and exclusions."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.downloads import csv_download
from components.layout import panel, section_header
from components.metrics import (
    format_compact_currency,
    format_count,
    format_currency,
    metric_row,
)
from components.tables import count_column, money_column
from components.theme import AMBER, EMERALD, INDIGO, ROSE
from services.quality_service import (
    cleaning_stages,
    excluded_summary,
    reconciliation,
)


SHORT_LABELS = {
    "Remove exact duplicates": "Exact duplicates",
    "Remove missing CustomerID": "Missing CustomerID",
    "Remove non-positive unit prices": "Non-positive price",
    "Remove zero quantities": "Zero quantity",
    "Separate returns and cancellations": "Returns & cancellations",
    "Set aside non-merchandise lines": "Non-merchandise",
}


def waterfall(stages, original):
    """Floating bars from the raw file to the eligible purchase lines."""

    labels, bases, heights, colors, texts = ["Raw records"], [0], [original], \
        [INDIGO], [f"{original:,}"]
    level = original

    for row in stages.itertuples():
        if row.Step == "Separate returns and cancellations":
            labels.append("Preprocessed")
            bases.append(0)
            heights.append(level)
            colors.append(INDIGO)
            texts.append(f"{level:,}")

        level -= row.Removed
        labels.append(SHORT_LABELS.get(row.Step, row.Step))
        bases.append(level)
        heights.append(row.Removed)
        colors.append(ROSE if row.Kind == "Removed" else AMBER)
        texts.append(f"−{row.Removed:,}")

    labels.append("Eligible purchases")
    bases.append(0)
    heights.append(level)
    colors.append(EMERALD)
    texts.append(f"{level:,}")

    fig = go.Figure(go.Bar(
        x=labels,
        y=heights,
        base=bases,
        marker_color=colors,
        text=texts,
        textposition="outside",
        cliponaxis=False,
        hovertemplate="%{x}: %{text} records<extra></extra>",
    ))
    fig.update_xaxes(type="category")
    fig.update_yaxes(title="Records", rangemode="tozero",
                     range=[0, original * 1.1])

    return fig


def render_pipeline(data):

    stages = cleaning_stages(data.cleaning, data.final)
    original = int(data.final["Original transaction records"])

    section_header(
        "Data-Cleaning Sequence",
        "Each step works on the records left by the previous one, so these "
        "counts are mutually exclusive and add up.",
    )

    with panel(
        "From Raw Records to Eligible Purchase Lines",
        "Red: removed. Amber: kept in a separate file, not deleted. Indigo and "
        "green: records remaining.",
        icon=":material/waterfall_chart:",
    ):
        render_chart(
            waterfall(stages, original), key="dq_waterfall", height=380,
            show_legend=False,
        )

    st.dataframe(
        stages,
        hide_index=True,
        column_config={
            "Before": count_column("Records before"),
            "Removed": count_column("Records removed or set aside"),
            "Remaining": count_column("Records after"),
            "Kind": "Treatment",
        },
    )
    st.caption(
        "Steps 1–4 come from cleaning_summary.csv; the last two from "
        "final_cleaning_summary.csv. Returns and cancellations are all lines "
        "with a \"C\" invoice or a negative quantity; non-merchandise codes "
        "(postage, carriage, manual adjustments, bank charges, discounts and "
        "commission) are removed from both purchases and negative lines."
    )

    csv_download(
        "Cleaning stages", stages, "retailiq_cleaning_stages.csv",
        key="dq_export_stages",
    )


def render_final_counts(data):

    final = data.final

    section_header(
        "Final Eligible Data",
        "Official counts from final_cleaning_summary.csv.",
    )

    metric_row([
        dict(label="Eligible Purchase Lines",
             value=format_count(final["Final purchase records"]),
             icon=":material/receipt_long:"),
        dict(label="Purchasing Customers",
             value=format_count(final["Unique purchasing customers"]),
             icon=":material/groups:"),
        dict(label="Purchase Invoices",
             value=format_count(final["Unique purchase invoices"]),
             icon=":material/receipt:"),
        dict(label="Products",
             value=format_count(final["Unique products"]),
             icon=":material/inventory_2:"),
        dict(label="Countries",
             value=format_count(final["Unique countries"]),
             icon=":material/public:"),
        dict(label="Gross Purchase Value",
             value=format_compact_currency(final["Gross purchase value (GBP)"]),
             description=format_currency(final["Gross purchase value (GBP)"])
             + ". Not net revenue or profit.",
             icon=":material/payments:"),
        dict(label="Negative Lines",
             value=format_count(final["Final return and cancellation records"]),
             icon=":material/assignment_return:"),
        dict(label="Absolute Negative Value",
             value=format_compact_currency(
                 final["Absolute negative-line value (GBP)"]
             ),
             description=format_currency(
                 final["Absolute negative-line value (GBP)"]
             ) + ". Reported separately; not subtracted from gross value.",
             icon=":material/money_off:"),
    ])


def render_reconciliation(data):

    checks = reconciliation(
        data.cleaning, data.final, data.review.purchases,
        data.review.negatives, data.excluded,
    )
    passed = int(checks["Passed"].sum())

    with st.expander(
        f"Reconciliation: {passed} of {len(checks)} checks passed",
        icon=":material/fact_check:" if passed == len(checks)
        else ":material/error:",
        expanded=passed != len(checks),
    ):
        st.caption(
            "The dashboard compares the summary exports with each other and "
            "with the processed files it loads."
        )
        st.dataframe(
            checks,
            hide_index=True,
            column_config={
                "Expected": st.column_config.NumberColumn(format="%,.2f"),
                "Observed": st.column_config.NumberColumn(format="%,.2f"),
                "Passed": st.column_config.CheckboxColumn("Passed"),
            },
        )


def render_exclusions(data):

    summary = excluded_summary(data.excluded)

    section_header(
        "Excluded Non-Merchandise Transactions",
        f"{len(data.excluded):,} lines in excluded_transactions.csv, kept for "
        "audit. They are not products, so they are left out of purchase value "
        "and product analysis.",
    )

    st.dataframe(
        summary,
        hide_index=True,
        column_order=["StockCode", "Description", "Direction", "Lines", "Value"],
        column_config={
            "Lines": count_column("Lines"),
            "Value": money_column("Value"),
        },
    )

    csv_download(
        "Excluded non-merchandise lines", data.excluded,
        "retailiq_excluded_non_merchandise.csv", key="dq_export_excluded",
    )


def render(data):

    render_pipeline(data)
    render_final_counts(data)
    render_reconciliation(data)
    render_exclusions(data)

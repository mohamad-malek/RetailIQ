"""Purchase Analytics: filtered commercial analysis of the transaction data."""

import streamlit as st

from components.charts import (
    monthly_bar_chart,
    ranked_bar_chart,
    render_chart,
)
from components.downloads import csv_download
from components.filters import reset_button, widget_key
from components.layout import (
    card_grid,
    empty_state,
    escape_markdown,
    page_header,
    section_header,
    show_data_error,
)
from components.metrics import format_count, format_currency, metric_row
from components.review import matching_method
from components.tables import (
    count_column,
    date_column,
    money_column,
    share_column,
)
from components.theme import FLAGGED, NEGATIVE, PRIMARY
from services.cancellation_service import (
    AMBIGUOUS,
    EXCEPTIONAL_LINE_VALUE,
    LIKELY,
    REVIEW_COLUMN,
    exceptional_pairs,
    status_breakdown,
)
from services.data_service import (
    DataError,
    load_observation_window,
    load_reviewed_transactions,
)
from services.export_service import export_filename
from services.insights_service import purchase_insights
from services.purchase_service import (
    PurchaseFilters,
    apply_filters,
    market_performance,
    monthly_negative,
    monthly_trend,
    product_catalog,
    product_label,
    product_performance,
    summarize_kpis,
    top_rows,
)


# label -> (column, value format on hover, prefix)
TREND_METRICS = {
    "Gross purchase value": ("GrossValue", ",.2f", "£"),
    "Purchase invoices": ("Invoices", ",.0f", ""),
    "Purchasing customers": ("Customers", ",.0f", ""),
    "Units purchased": ("Units", ",.0f", ""),
}

# label -> (column, likely-cancelled column or None, value format, prefix)
PRODUCT_RANKINGS = {
    "Gross value": ("GrossValue", "LikelyCancelledValue", ",.2f", "£"),
    "Quantity": ("Units", "LikelyCancelledUnits", ",.0f", ""),
    "Invoice count": ("Invoices", None, ",.0f", ""),
}

# Filters


def render_filters(data_dates, countries, catalog):
    """Draw the filter panel; return ``None`` while a date range is incomplete."""

    first, last = data_dates

    with st.container(border=True):
        date_box, country_box, product_box = st.columns([1, 1.2, 1.8])

        dates = date_box.date_input(
            "Date range",
            value=(first, last),
            min_value=first,
            max_value=last,
            format="DD/MM/YYYY",
            key=widget_key("pa", "dates"),
            persist_state="session",
        )

        chosen_countries = country_box.multiselect(
            "Countries",
            countries,
            placeholder="All countries",
            key=widget_key("pa", "countries"),
            persist_state="session",
        )

        chosen_products = product_box.multiselect(
            "Products (search by StockCode or description)",
            list(catalog.index),
            format_func=lambda code: product_label(code, catalog),
            filter_mode="contains",
            placeholder="All products",
            key=widget_key("pa", "products"),
            persist_state="session",
        )

        complete = len(dates) == 2
        changed = (
            bool(chosen_countries)
            or bool(chosen_products)
            or not complete
            or tuple(dates) != (first, last)
        )

        summary, action = st.columns([4, 1], vertical_alignment="center")

        if complete:
            summary.caption(
                f"Showing {dates[0]:%d %b %Y} – {dates[1]:%d %b %Y} · "
                f"{len(chosen_countries) or 'all'} "
                f"{'country' if len(chosen_countries) == 1 else 'countries'} · "
                f"{len(chosen_products) or 'all'} "
                f"{'product' if len(chosen_products) == 1 else 'products'}"
            )

        with action:
            reset_button("pa", changed)

    if not complete:
        st.info(
            "Select an end date to complete the date range.",
            icon=":material/event:",
        )
        return None

    return PurchaseFilters(
        start=dates[0],
        end=dates[1],
        countries=tuple(chosen_countries),
        products=tuple(chosen_products),
    )


# Headline figures


def render_kpis(kpis, filters):

    per_invoice_label = (
        "Selected-Line Value per Invoice"
        if filters.products
        else "Average Value per Invoice"
    )

    per_invoice = (
        "—"
        if kpis["value_per_invoice"] is None
        else format_currency(kpis["value_per_invoice"])
    )

    metric_row(
        [
            dict(
                label="Gross Purchase Value",
                value=format_currency(kpis["gross_value"]),
                description="Eligible purchase lines. Not net revenue or profit.",
                icon=":material/payments:",
            ),
            dict(
                label="Purchase Invoices",
                value=format_count(kpis["invoices"]),
                description="Distinct purchase invoices in the selection.",
                icon=":material/receipt_long:",
            ),
            dict(
                label="Purchasing Customers",
                value=format_count(kpis["customers"]),
                description="Distinct identified customers in the selection.",
                icon=":material/groups:",
            ),
            dict(
                label=per_invoice_label,
                value=per_invoice,
                description=(
                    "Selected purchase value divided by the invoices that "
                    "contain it."
                ),
                icon=":material/shopping_bag:",
            ),
            dict(
                label="Units Purchased",
                value=format_count(kpis["units"]),
                description="Quantity on eligible purchase lines.",
                icon=":material/inventory_2:",
            ),
            dict(
                label="Absolute Negative Value",
                value=format_currency(kpis["negative_value"]),
                description=(
                    "Cancellation and return lines dated within the selection. "
                    "Reported separately; not subtracted from purchases."
                ),
                icon=":material/assignment_return:",
            ),
        ],
        per_row=3,
    )

    if filters.products:
        st.caption(
            ":material/info: A product filter is active. The per-invoice value "
            "counts only the selected product lines, not complete invoice "
            "totals."
        )

    if kpis["likely_cancelled_value"] > 0:
        share = kpis["likely_cancelled_value"] / kpis["gross_value"] * 100
        st.caption(
            f":material/flag: {format_currency(kpis['likely_cancelled_value'])} "
            f"({share:.1f}%) of the gross value is on purchase lines with a "
            "likely matching cancellation. The totals above still include it."
        )


def render_insights(insights):

    section_header("Key Insights", "Descriptive facts about the selection")

    def show(insight):
        st.markdown(f"**{insight.title}**")
        st.markdown(escape_markdown(insight.text))

    card_grid(insights, show, per_row=3)


# Tabs


def render_trends(monthly):

    metric = st.segmented_control(
        "Metric",
        list(TREND_METRICS),
        default="Gross purchase value",
        required=True,
        key="pa_trend_metric",
        persist_state="session",
    )

    column, value_format, prefix = TREND_METRICS[metric]

    with st.container(border=True):
        section_header(f"Monthly {metric.lower()}")

        fig = monthly_bar_chart(
            monthly, column, metric, value_format=value_format, prefix=prefix
        )
        render_chart(fig, key="pa_monthly", height=380, show_legend=False)

        st.caption(
            "Hatched bars are partial months (cut by the date selection or by "
            "the end of the data). Months with no matching purchases show zero. "
            "Monthly customer and invoice counts are distinct per month and "
            "should not be added together."
        )

    with st.expander("Monthly figures", icon=":material/table:"):
        st.dataframe(
            monthly,
            hide_index=True,
            column_config={
                "GrossValue": money_column("Gross purchase value"),
                "Invoices": count_column("Invoices"),
                "Customers": count_column("Customers"),
                "Units": count_column("Units"),
                "DaysCovered": count_column("Days covered"),
                "DaysInMonth": count_column("Days in month"),
                "Partial": "Partial",
            },
        )


def render_markets(markets):

    top = markets.head(10)

    with st.container(border=True):
        section_header("Top Markets", "Ten highest by gross purchase value")

        hover = [
            f"<b>{row.Country}</b><br>"
            f"Gross purchase value: {format_currency(row.GrossValue)}<br>"
            f"Share: {row.SharePct:.2f}%<br>"
            f"Invoices: {row.Invoices:,}<br>"
            f"Customers: {row.Customers:,}"
            for row in top.itertuples()
        ]

        fig = ranked_bar_chart(
            top["Country"],
            [("Gross purchase value", top["GrossValue"], PRIMARY)],
            hover,
            prefix="£",
        )
        fig.update_traces(
            text=[f"{share:.1f}%" for share in top["SharePct"]],
            textposition="outside",
            cliponaxis=False,
        )
        # Leave room for the label beyond the longest bar.
        fig.update_xaxes(range=[0, top["GrossValue"].max() * 1.12])

        render_chart(
            fig,
            key="pa_markets",
            height=max(220, 36 * len(top) + 60),
            show_legend=False,
        )

    section_header(
        "Market Performance",
        "A customer who bought from two countries is counted in both.",
    )

    st.dataframe(
        markets,
        hide_index=True,
        column_order=[
            "Country", "GrossValue", "SharePct", "Invoices", "Customers",
            "Units",
        ],
        column_config={
            "GrossValue": money_column("Gross purchase value"),
            "SharePct": share_column(),
            "Invoices": count_column("Invoices"),
            "Customers": count_column("Customers"),
            "Units": count_column("Units"),
        },
    )


def render_products(products, catalog):

    ranking = st.segmented_control(
        "Rank products by",
        list(PRODUCT_RANKINGS),
        default="Gross value",
        required=True,
        key="pa_product_ranking",
        persist_state="session",
    )

    column, cancelled_column, value_format, prefix = PRODUCT_RANKINGS[ranking]
    top = top_rows(products, column, "StockCode")

    with st.container(border=True):
        section_header(f"Top Products by {ranking.lower()}")

        labels = [
            product_label(code, catalog, max_length=40)
            for code in top["StockCode"]
        ]

        hover = [
            f"<b>{product_label(row.StockCode, catalog)}</b><br>"
            f"Gross purchase value: {format_currency(row.GrossValue)}<br>"
            f"Units: {row.Units:,}<br>"
            f"Invoices: {row.Invoices:,}<br>"
            f"On likely-cancelled lines: "
            f"{format_currency(row.LikelyCancelledValue)} "
            f"({row.LikelyCancelledUnits:,} units)"
            for row in top.itertuples()
        ]

        if cancelled_column is None:
            series = [(ranking, top[column], PRIMARY)]
        else:
            series = [
                (
                    "No likely cancellation",
                    top[column] - top[cancelled_column],
                    PRIMARY,
                ),
                ("Likely cancellation match", top[cancelled_column], FLAGGED),
            ]

        fig = ranked_bar_chart(labels, series, hover, prefix=prefix)

        render_chart(
            fig,
            key="pa_products",
            height=max(240, 36 * len(top) + 90),
            show_legend=cancelled_column is not None,
        )

        if cancelled_column is not None:
            st.caption(
                "Each full bar is the official gross total. The amber part "
                "sits on lines with a likely matching cancellation."
            )

    section_header(
        "Product Performance",
        f"{format_count(len(products))} products · click a column to sort",
    )

    st.dataframe(
        products,
        hide_index=True,
        height=420,
        column_order=[
            "StockCode", "Description", "GrossValue", "SharePct", "Units",
            "Invoices", "LikelyCancelledValue",
        ],
        column_config={
            "Description": st.column_config.TextColumn(width="large"),
            "GrossValue": money_column("Gross purchase value"),
            "SharePct": share_column(),
            "Units": count_column("Units"),
            "Invoices": count_column("Invoices"),
            "LikelyCancelledValue": money_column("With likely cancellation match"),
        },
    )


def render_negative_transactions(purchases, negatives, monthly, pairs):

    st.info(
        "Negative lines are shown on their own. They are not subtracted from "
        "gross purchase value, and a negative line is not necessarily a "
        "product return that can be traced to a purchase.",
        icon=":material/call_split:",
    )

    if negatives.empty:
        empty_state("No negative transaction lines match these filters.")
    else:
        lines = negatives[negatives["Quantity"] < 0]

        metric_row([
            dict(
                label="Negative Lines",
                value=format_count(len(lines)),
            ),
            dict(
                label="Cancellation Invoices",
                value=format_count(lines["InvoiceNo"].nunique()),
                description="Distinct invoices containing negative lines.",
            ),
            dict(
                label="Customers Affected",
                value=format_count(lines["CustomerID"].nunique()),
            ),
            dict(
                label="Absolute Negative Value",
                value=format_currency(-lines["TotalPrice"].sum()),
            ),
        ])

        with st.container(border=True):
            section_header("Monthly Absolute Negative Value")

            fig = monthly_bar_chart(
                monthly, "AbsoluteValue", "Absolute negative value",
                value_format=",.2f", prefix="£", color=NEGATIVE,
            )
            render_chart(fig, key="pa_negative", height=320, show_legend=False)

        section_header(
            "Cancellation Review of Negative Lines",
            "Whether each negative line can be traced to an earlier purchase",
        )

        st.dataframe(
            status_breakdown(negatives),
            hide_index=True,
            column_config={
                "Lines": count_column("Lines"),
                "AbsoluteValue": money_column("Absolute value"),
            },
        )

    render_flagged_purchases(purchases, pairs)
    matching_method()


def render_flagged_purchases(purchases, pairs):

    section_header(
        "Exceptional Purchases with a Likely Cancellation",
        f"Selected purchase lines of {format_currency(EXCEPTIONAL_LINE_VALUE)} "
        "or more. The cancellation may be dated outside the selected range.",
        icon=":material/flag:",
    )

    flagged = exceptional_pairs(pairs, purchases)

    if flagged.empty:
        st.caption("None in this selection.")
    else:
        st.dataframe(
            flagged,
            hide_index=True,
            column_config={
                "Quantity": count_column("Quantity"),
                "UnitPrice": money_column("Unit price"),
                "Value": money_column("Value"),
                "PurchaseInvoice": "Purchase invoice",
                "PurchaseDate": date_column("Purchased"),
                "CancellationInvoice": "Cancellation invoice",
                "CancellationDate": date_column("Cancelled"),
                "LagDays": count_column("Lag (days)"),
            },
        )

    ambiguous = purchases[
        (purchases[REVIEW_COLUMN] == AMBIGUOUS)
        & (purchases["TotalPrice"] >= EXCEPTIONAL_LINE_VALUE)
    ]
    likely_lines = int((purchases[REVIEW_COLUMN] == LIKELY).sum())

    st.caption(
        f"All values: {format_count(likely_lines)} selected purchase lines "
        f"have a likely match. A further {format_count(len(ambiguous))} large "
        "line(s) have only ambiguous candidates and are not treated as "
        "cancelled."
    )


def render_exports(filters, exports):
    """exports: list of (title, file stem, table)."""

    section_header(
        "Download the Current Selection",
        "CSV files reflect the active filters. Files are generated when you "
        "click.",
    )

    for title, stem, table in exports:
        csv_download(
            title, table, export_filename(stem, filters), f"pa_export_{stem}"
        )


# Page


def render():

    page_header(
        "BUSINESS INTELLIGENCE",
        "Purchase Analytics",
        "Explore markets, products, purchasing trends and negative "
        "transactions in the historical data.",
    )

    try:
        review = load_reviewed_transactions()
        window = load_observation_window()
    except DataError as error:
        show_data_error(error)
        return

    all_purchases, all_negatives = review.purchases, review.negatives
    catalog = product_catalog(all_purchases, all_negatives)

    countries = sorted(
        set(all_purchases["Country"]) | set(all_negatives["Country"])
    )

    data_dates = (
        min(window[0], all_negatives["InvoiceDate"].min().date()),
        max(window[1], all_negatives["InvoiceDate"].max().date()),
    )

    filters = render_filters(data_dates, countries, catalog)

    if filters is None:
        return

    purchases = apply_filters(all_purchases, filters)
    negatives = apply_filters(all_negatives, filters)

    if purchases.empty and negatives.empty:
        empty_state(
            "No purchases or negative transactions match these filters. "
            "Widen the selection or use Reset filters."
        )
        return

    kpis = summarize_kpis(purchases, negatives)
    monthly = monthly_trend(purchases, filters.start, filters.end, window)
    negative_monthly = monthly_negative(
        negatives, filters.start, filters.end, window
    )
    markets = market_performance(purchases)
    products = product_performance(purchases, catalog)

    render_kpis(kpis, filters)

    if purchases.empty:
        empty_state(
            "No purchases match these filters. Negative transactions are still "
            "available below."
        )
    else:
        render_insights(
            purchase_insights(
                purchases, monthly, markets, products, review.pairs, catalog
            )
        )

    trends_tab, markets_tab, products_tab, negative_tab, export_tab = st.tabs([
        ":material/show_chart: Trends",
        ":material/public: Markets",
        ":material/inventory_2: Products",
        ":material/assignment_return: Returns & Cancellations",
        ":material/download: Export",
    ])

    with trends_tab:
        if purchases.empty:
            empty_state("No purchases to chart.")
        else:
            render_trends(monthly)

    with markets_tab:
        if purchases.empty:
            empty_state("No market data for this selection.")
        else:
            render_markets(markets)

    with products_tab:
        if purchases.empty:
            empty_state("No product data for this selection.")
        else:
            render_products(products, catalog)

    with negative_tab:
        render_negative_transactions(
            purchases, negatives, negative_monthly, review.pairs
        )

    with export_tab:
        render_exports(filters, [
            ("Product performance", "product_performance", products),
            ("Market performance", "market_performance", markets),
            ("Monthly purchasing trends", "monthly_trends", monthly),
            ("Purchase records", "purchase_records", purchases),
            ("Negative transaction records", "negative_records", negatives),
        ])

    st.divider()
    st.caption(
        "Historical data for identified customers only. Gross purchase value "
        "is not net revenue or profit and is not adjusted for subsequent "
        "returns. Insights are descriptive and do not show causes."
    )

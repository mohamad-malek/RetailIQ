"""Filtering and aggregation for Purchase Analytics.

Pure pandas functions with no Streamlit calls, so they can be tested directly.
Definitions follow the notebooks:

* Gross purchase value: sum of ``TotalPrice`` over eligible purchase lines.
* Absolute negative value: minus the sum of ``TotalPrice`` over lines with a
  negative quantity. It is reported separately and never netted off.
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd

from services.cancellation_service import LIKELY, REVIEW_COLUMN


@dataclass(frozen=True)
class PurchaseFilters:
    """Active page filters. An empty tuple means "no restriction"."""

    start: date
    end: date
    countries: tuple = ()
    products: tuple = ()


def apply_filters(frame, filters):
    """Apply the same date, country and product filter to any transaction set."""

    first_moment = pd.Timestamp(filters.start)
    after_last_day = pd.Timestamp(filters.end) + pd.Timedelta(days=1)

    mask = (
        (frame["InvoiceDate"] >= first_moment)
        & (frame["InvoiceDate"] < after_last_day)
    )

    if filters.countries:
        mask &= frame["Country"].isin(filters.countries)

    if filters.products:
        mask &= frame["StockCode"].isin(filters.products)

    return frame[mask]


def product_catalog(purchases, negatives):
    """One description per StockCode, used for labels and product search.

    The first description in the purchase data is used (as in the EDA export
    ``product_sales.csv``); codes that only occur in negative lines fall back to
    their first description there.
    """

    combined = pd.concat(
        [purchases[["StockCode", "Description"]],
         negatives[["StockCode", "Description"]]]
    )

    return (
        combined.groupby("StockCode")["Description"]
        .first()
        .fillna("No description")
        .sort_index()
    )


def product_label(code, catalog, max_length=None):

    description = str(catalog.get(code, "No description")).strip()

    if max_length and len(description) > max_length:
        description = description[: max_length - 1].rstrip() + "…"

    return f"{code} · {description}"


def absolute_negative_value(negatives):

    lines = negatives.loc[negatives["Quantity"] < 0, "TotalPrice"]

    return float(-lines.sum()) if len(lines) else 0.0


def summarize_kpis(purchases, negatives):

    gross = float(purchases["TotalPrice"].sum())
    invoices = int(purchases["InvoiceNo"].nunique())

    likely_value = 0.0

    if REVIEW_COLUMN in purchases:
        likely = purchases[REVIEW_COLUMN] == LIKELY
        likely_value = float(purchases.loc[likely, "TotalPrice"].sum())

    return {
        "gross_value": gross,
        "invoices": invoices,
        "customers": int(purchases["CustomerID"].nunique()),
        # Undefined (not zero) when nothing was purchased.
        "value_per_invoice": gross / invoices if invoices else None,
        "units": int(purchases["Quantity"].sum()),
        "negative_value": absolute_negative_value(negatives),
        "likely_cancelled_value": likely_value,
    }


# Monthly series


def month_coverage(months, start, end, window):
    """How many days of each month are inside both selection and dataset.

    months: iterable of "YYYY-MM" strings.
    window: (first date, last date) of the observation period.
    """

    first_day = pd.Timestamp(max(start, window[0]))
    last_day = pd.Timestamp(min(end, window[1]))

    rows = []

    for month in months:
        period = pd.Period(month, freq="M")
        month_start = period.start_time.normalize()
        month_end = period.end_time.normalize()

        overlap = (min(month_end, last_day) - max(month_start, first_day)).days
        covered = max(overlap + 1, 0)

        rows.append({
            "Month": month,
            "DaysCovered": covered,
            "DaysInMonth": period.days_in_month,
            "Partial": covered < period.days_in_month,
        })

    return pd.DataFrame(
        rows, columns=["Month", "DaysCovered", "DaysInMonth", "Partial"]
    )


def _month_range(start, end):

    return [str(p) for p in pd.period_range(start, end, freq="M")]


def _month_keys(frame):

    return frame["InvoiceDate"].dt.strftime("%Y-%m")


def monthly_trend(purchases, start, end, window):
    """Monthly purchasing measures for every month in the selected range.

    Months without matching purchases appear with zeros. Customers and invoices
    are distinct counts per month and therefore must not be summed.
    """

    months = _month_range(start, end)

    totals = (
        purchases.groupby(_month_keys(purchases))
        .agg(
            GrossValue=("TotalPrice", "sum"),
            Invoices=("InvoiceNo", "nunique"),
            Customers=("CustomerID", "nunique"),
            Units=("Quantity", "sum"),
        )
        .reindex(months, fill_value=0)
        .rename_axis("Month")
        .reset_index()
    )

    return totals.merge(
        month_coverage(months, start, end, window), on="Month", how="left"
    )


def monthly_negative(negatives, start, end, window):

    months = _month_range(start, end)
    lines = negatives[negatives["Quantity"] < 0]

    totals = (
        lines.groupby(_month_keys(lines))
        .agg(
            AbsoluteValue=("TotalPrice", "sum"),
            Lines=("InvoiceNo", "size"),
        )
        .reindex(months, fill_value=0)
        .rename_axis("Month")
        .reset_index()
    )

    totals["AbsoluteValue"] = totals["AbsoluteValue"].astype(float).abs()

    return totals.merge(
        month_coverage(months, start, end, window), on="Month", how="left"
    )


# Market and product performance


def _add_share(table):

    total = table["GrossValue"].sum()
    table["SharePct"] = table["GrossValue"] / total * 100 if total else 0.0

    return table


def market_performance(purchases):
    """One row per country, ordered by gross purchase value."""

    table = (
        purchases.groupby("Country")
        .agg(
            GrossValue=("TotalPrice", "sum"),
            Invoices=("InvoiceNo", "nunique"),
            Customers=("CustomerID", "nunique"),
            Units=("Quantity", "sum"),
        )
        .reset_index()
        .sort_values(["GrossValue", "Country"], ascending=[False, True])
        .reset_index(drop=True)
    )

    return _add_share(table)


def product_performance(purchases, catalog):
    """One row per StockCode, ordered by gross purchase value.

    ``LikelyCancelled*`` columns show the part of each total that sits on lines
    with a likely matching cancellation. The totals themselves are unchanged.
    """

    flagged = (
        purchases[REVIEW_COLUMN] == LIKELY
        if REVIEW_COLUMN in purchases
        else pd.Series(False, index=purchases.index)
    )

    table = (
        purchases.assign(
            _cancelled_value=purchases["TotalPrice"].where(flagged, 0.0),
            _cancelled_units=purchases["Quantity"].where(flagged, 0),
        )
        .groupby("StockCode")
        .agg(
            GrossValue=("TotalPrice", "sum"),
            Units=("Quantity", "sum"),
            Invoices=("InvoiceNo", "nunique"),
            LikelyCancelledValue=("_cancelled_value", "sum"),
            LikelyCancelledUnits=("_cancelled_units", "sum"),
        )
        .reset_index()
    )

    table.insert(1, "Description", table["StockCode"].map(catalog))

    table = (
        table.sort_values(["GrossValue", "StockCode"], ascending=[False, True])
        .reset_index(drop=True)
    )

    return _add_share(table)


def top_rows(table, measure, key, count=10):
    """Largest ``count`` rows by ``measure`` with a deterministic tie-break."""

    return table.sort_values(
        [measure, key], ascending=[False, True]
    ).head(count)

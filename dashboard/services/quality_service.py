"""Data-quality and cleaning views for the Data Quality Center.

The official cleaning was done once in notebook 01. These functions only
describe its exports and check that they agree with each other and with the
processed files. Nothing is re-cleaned or overwritten.

Two kinds of counts must not be confused:

* **Initial quality issues** (``data_quality_report.csv``) were counted
  independently on the raw file. One row can have several issues, so these
  counts overlap and must not be added together.
* **Sequential cleaning removals** (``cleaning_summary.csv``) count the rows
  removed by each step *after* the previous steps. They do add up.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from services.cancellation_service import (
    AMBIGUOUS,
    REVIEW_COLUMN,
    STATUSES,
)
from services.filtering import contains_text


# Field definitions from the UCI Machine Learning Repository dataset page,
# with the role each field plays in this project.

FIELDS = [
    ("InvoiceNo", "Invoice number, unique per transaction. A number starting "
     "with \"C\" marks a cancellation.", "Text",
     "Counts purchase invoices (Frequency); identifies cancellations."),
    ("StockCode", "Product (item) code, unique per product.", "Text",
     "Product analysis; non-merchandise codes are excluded."),
    ("Description", "Product name.", "Text",
     "Display only."),
    ("Quantity", "Quantity of the product per transaction line.", "Integer",
     "Units; negative values are returns or cancellations."),
    ("InvoiceDate", "Date and time the transaction was generated.",
     "Date and time", "Recency, monthly trends and prediction windows."),
    ("UnitPrice", "Price per unit in pounds sterling (GBP).", "Decimal",
     "Line value = Quantity × UnitPrice."),
    ("CustomerID", "Customer number, unique per customer.", "Text",
     "Customer-level analysis; rows without it are removed."),
    ("Country", "Country where the customer resides.", "Text",
     "Market analysis."),
]

SET_ASIDE_RETURNS = "Separate returns and cancellations"
SET_ASIDE_NON_MERCHANDISE = "Set aside non-merchandise lines"


def field_table(missing_values):
    """Schema with definitions and the raw missing-value counts."""

    table = pd.DataFrame(
        FIELDS, columns=["Field", "Definition", "Type", "Role"]
    )

    return table.merge(
        missing_values[["Field", "Missing_Count", "Missing_Percentage"]],
        on="Field", how="left",
    )


def quality_issues(report):
    """Initial issue counts without the "Total records" row."""

    return report[report["Quality Issue"] != "Total records"].reset_index(
        drop=True
    )


def overlap_facts(report, cleaning):
    """Differences between initial counts and sequential removals.

    They show that issues overlap: rows already removed by an earlier step are
    not removed again.
    """

    issues = report.set_index("Quality Issue")["Count"]
    removed = cleaning.set_index("Step")["Removed"]

    missing_raw = int(issues["Missing CustomerID"])
    missing_removed = int(removed["Remove missing CustomerID"])
    price_raw = int(issues["Negative unit price"] + issues["Zero unit price"])
    price_removed = int(removed["Remove non-positive unit prices"])

    return {
        "missing_id_raw": missing_raw,
        "missing_id_removed": missing_removed,
        "duplicates_without_id": missing_raw - missing_removed,
        "price_raw": price_raw,
        "price_removed": price_removed,
        "price_removed_earlier": price_raw - price_removed,
    }


def cleaning_stages(cleaning, final):
    """All stages from the raw file to the eligible purchase lines.

    The first four steps remove rows. The last two set rows aside in separate
    files: they are kept for analysis and audit, not deleted.
    """

    stages = cleaning[["Step", "Before", "Removed", "Remaining"]].copy()
    stages["Kind"] = "Removed"

    preprocessed = int(final["Preprocessed records"])
    returns = int(final["Final return and cancellation records"])
    excluded = int(final["Excluded non-merchandise records"])

    extra = pd.DataFrame([
        {
            "Step": SET_ASIDE_RETURNS,
            "Before": preprocessed,
            "Removed": returns,
            "Remaining": preprocessed - returns,
            "Kind": "Set aside (returns_cancellations.csv)",
        },
        {
            "Step": SET_ASIDE_NON_MERCHANDISE,
            "Before": preprocessed - returns,
            "Removed": excluded,
            "Remaining": preprocessed - returns - excluded,
            "Kind": "Set aside (excluded_transactions.csv)",
        },
    ])

    return pd.concat([stages, extra], ignore_index=True)


def reconciliation(cleaning, final, purchases, negatives, excluded):
    """Consistency checks between the exports and the processed files."""

    checks = []

    def check(name, expected, observed, tolerance=0):
        checks.append({
            "Check": name,
            "Expected": float(expected),
            "Observed": float(observed),
            "Passed": bool(abs(float(expected) - float(observed)) <= tolerance),
        })

    for row in cleaning.itertuples():
        check(f"{row.Step}: before − removed = remaining",
              row.Before - row.Removed, row.Remaining)

    chained = (cleaning["Before"].iloc[1:].to_numpy()
               == cleaning["Remaining"].iloc[:-1].to_numpy()).all()
    check("Each step starts where the previous one ended", 1, int(chained))

    check("Raw records equal the first step's input",
          final["Original transaction records"], cleaning["Before"].iloc[0])
    check("Preprocessed records equal the last step's output",
          final["Preprocessed records"], cleaning["Remaining"].iloc[-1])
    check("Purchases + returns + non-merchandise = preprocessed",
          final["Preprocessed records"],
          len(purchases) + len(negatives) + len(excluded))
    check("Purchase lines in cleaned_purchases.csv",
          final["Final purchase records"], len(purchases))
    check("Lines in returns_cancellations.csv",
          final["Final return and cancellation records"], len(negatives))
    check("Lines in excluded_transactions.csv",
          final["Excluded non-merchandise records"], len(excluded))
    check("Purchasing customers",
          final["Unique purchasing customers"],
          purchases["CustomerID"].nunique())
    check("Purchase invoices",
          final["Unique purchase invoices"], purchases["InvoiceNo"].nunique())
    check("Products", final["Unique products"],
          purchases["StockCode"].nunique())
    check("Countries", final["Unique countries"],
          purchases["Country"].nunique())
    check("Gross purchase value (£)", final["Gross purchase value (GBP)"],
          round(purchases["TotalPrice"].sum(), 2), tolerance=0.005)
    check("Absolute negative-line value (£)",
          final["Absolute negative-line value (GBP)"],
          round(-negatives.loc[negatives["Quantity"] < 0, "TotalPrice"].sum(),
                2),
          tolerance=0.005)

    return pd.DataFrame(checks)


def excluded_summary(excluded):
    """Non-merchandise lines by code and direction."""

    table = excluded.assign(
        Direction=np.where(excluded["Quantity"] < 0, "Negative line",
                           "Purchase line")
    )

    return (
        table.groupby(["StockCode", "Direction"])
        .agg(
            Description=("Description", "first"),
            Lines=("InvoiceNo", "size"),
            Value=("TotalPrice", "sum"),
        )
        .reset_index()
        .sort_values(["Lines", "StockCode"], ascending=[False, True],
                     ignore_index=True)
    )


def negative_facts(negatives):
    """Headline facts about the separated negative lines."""

    cancelled_invoice = negatives["InvoiceNo"].str.upper().str.startswith("C")
    negative = negatives["Quantity"] < 0

    return {
        "lines": len(negatives),
        "value": float(-negatives.loc[negative, "TotalPrice"].sum()),
        "customers": int(negatives["CustomerID"].nunique()),
        "invoices": int(negatives["InvoiceNo"].nunique()),
        "cancellation_prefix": int(cancelled_invoice.sum()),
        "negative_quantity": int(negative.sum()),
    }


def status_by_side(purchases, negatives):
    """Lines and value per review status, for negative and purchase lines."""

    rows = []

    for status in STATUSES:
        neg = negatives[negatives[REVIEW_COLUMN] == status]
        pur = purchases[purchases[REVIEW_COLUMN] == status]
        rows.append({
            "Status": status,
            "NegativeLines": len(neg),
            "NegativeValue": float(-neg["TotalPrice"].sum()),
            "PurchaseLines": len(pur),
            "PurchaseValue": float(pur["TotalPrice"].sum()),
        })

    return pd.DataFrame(rows)


def threshold_context(purchases, pairs, threshold):
    """What a given exceptional-line threshold selects."""

    large_pairs = pairs[pairs["Value"] >= threshold]
    ambiguous_large = purchases[
        (purchases[REVIEW_COLUMN] == AMBIGUOUS)
        & (purchases["TotalPrice"] >= threshold)
    ]

    return {
        "threshold": float(threshold),
        "share_below": float(
            (purchases["TotalPrice"] < threshold).mean() * 100
        ),
        "purchase_lines_at_or_above": int(
            (purchases["TotalPrice"] >= threshold).sum()
        ),
        "likely_lines": len(large_pairs),
        "likely_value": float(large_pairs["Value"].sum()),
        "likely_customers": int(large_pairs["CustomerID"].nunique()),
        "ambiguous_lines": len(ambiguous_large),
        "likely_share_of_gross": float(
            large_pairs["Value"].sum() / purchases["TotalPrice"].sum() * 100
        ),
    }


def line_value_percentiles(purchases, levels=(0.5, 0.9, 0.99, 0.999)):

    return {
        level: float(value)
        for level, value in purchases["TotalPrice"].quantile(levels).items()
    }


@dataclass(frozen=True)
class NegativeFilters:

    statuses: tuple = ()
    id_query: str = ""
    invoice_query: str = ""
    min_value: float | None = None


def filter_negatives(negatives, filters):
    """Negative lines by review status, customer, invoice and size."""

    mask = (
        contains_text(negatives["CustomerID"], filters.id_query)
        & contains_text(negatives["InvoiceNo"], filters.invoice_query)
    )

    if filters.statuses:
        mask &= negatives[REVIEW_COLUMN].isin(filters.statuses)

    if filters.min_value is not None:
        mask &= -negatives["TotalPrice"] >= filters.min_value

    return negatives[mask]


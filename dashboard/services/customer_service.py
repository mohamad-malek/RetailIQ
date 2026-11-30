"""Customer segmentation views and the Customer 360 profile.

Pure pandas functions. Segment assignments, RFM values and marketing fields are
read from the official exports and never recalculated or modified.

All Recency, Frequency and Monetary values handled here describe the **full
observation period**. They are not valid inputs for the prediction models,
which use a 180-day window (see ``prediction_service``).
"""

from dataclasses import dataclass

import pandas as pd

from services.cancellation_service import (
    AMBIGUOUS,
    EXCEPTIONAL_LINE_VALUE,
    LIKELY,
    REVIEW_COLUMN,
)
from services.data_service import DataError
from services.filtering import contains_text, within
from services.purchase_service import (
    absolute_negative_value,
    monthly_trend,
    product_performance,
)


SEGMENTS = [
    "High-Value Loyal Customers",
    "Established Repeat Customers",
    "Recent Low-Value Customers",
    "Inactive Low-Value Customers",
]

HIGH_VALUE_SEGMENT = SEGMENTS[0]

PRIORITY_ORDER = ["Very High", "High", "Medium", "Low"]

RFM = ["Recency", "Frequency", "Monetary"]

SORT_OPTIONS = {
    "Historical gross value": "Monetary",
    "Recency (days)": "Recency",
    "Frequency (invoices)": "Frequency",
    "Retention priority": "Retention_Priority",
    "Customer ID": "CustomerID",
}


def validate_customers(customers):
    """Check the properties the customer pages depend on."""

    if not customers["CustomerID"].is_unique:
        raise DataError("segmented_customers.csv repeats a CustomerID.")

    unknown = set(customers["Segment"]) - set(SEGMENTS)

    if unknown:
        raise DataError(
            "segmented_customers.csv has unknown segment(s): "
            f"{', '.join(sorted(unknown))}."
        )

    unknown = set(customers["Retention_Priority"]) - set(PRIORITY_ORDER)

    if unknown:
        raise DataError(
            "segmented_customers.csv has unknown retention priorities: "
            f"{', '.join(sorted(unknown))}."
        )

    return customers


# Customer explorer


@dataclass(frozen=True)
class CustomerFilters:
    """Explorer filters. Empty tuples and ``None`` bounds mean no restriction."""

    segments: tuple = ()
    priorities: tuple = ()
    id_query: str = ""
    recency: tuple = (None, None)
    frequency: tuple = (None, None)
    monetary: tuple = (None, None)


def filter_customers(customers, filters):

    mask = (
        contains_text(customers["CustomerID"], filters.id_query)
        & within(customers["Recency"], filters.recency)
        & within(customers["Frequency"], filters.frequency)
        & within(customers["Monetary"], filters.monetary)
    )

    if filters.segments:
        mask &= customers["Segment"].isin(filters.segments)

    if filters.priorities:
        mask &= customers["Retention_Priority"].isin(filters.priorities)

    return customers[mask]


def sort_customers(customers, column, ascending):
    """Sort with CustomerID as a stable tie-break.

    Retention priority sorts by rank: ascending starts at "Very High".
    """

    def rank(series):
        if series.name == "Retention_Priority":
            return series.map(PRIORITY_ORDER.index)
        return series

    if column == "CustomerID":
        return customers.sort_values(column, ascending=ascending)

    return customers.sort_values(
        [column, "CustomerID"], ascending=[ascending, True], key=rank
    )


def _percent(part, whole):

    return part / whole * 100 if whole else 0.0


def selection_summary(selected, everyone):
    """Headline figures for a selection, with shares of the whole population."""

    value = float(selected["Monetary"].sum())

    return {
        "customers": len(selected),
        "customer_share": _percent(len(selected), len(everyone)),
        "value": value,
        "value_share": _percent(value, everyone["Monetary"].sum()),
        **{
            f"median_{name.lower()}": (
                float(selected[name].median()) if len(selected) else None
            )
            for name in RFM
        },
    }


def segment_breakdown(selected, everyone):
    """Selected customers per segment with two explicit denominators.

    ShareOfSelectionPct: of all *selected* customers.
    ShareOfSegmentPct: of all customers *in that segment*.
    """

    picked = selected.groupby("Segment")["Monetary"]
    total = everyone.groupby("Segment").size()

    table = pd.DataFrame({"Segment": SEGMENTS})
    table["Selected"] = (
        picked.size().reindex(SEGMENTS, fill_value=0).to_numpy()
    )
    table["ShareOfSelectionPct"] = [
        _percent(count, len(selected)) for count in table["Selected"]
    ]
    table["SegmentTotal"] = total.reindex(SEGMENTS, fill_value=0).to_numpy()
    table["ShareOfSegmentPct"] = [
        _percent(count, whole)
        for count, whole in zip(table["Selected"], table["SegmentTotal"])
    ]
    table["SelectedValue"] = (
        picked.sum().reindex(SEGMENTS, fill_value=0.0).to_numpy()
    )

    return table


def segment_overview(summary, customers, pairs):
    """Official segment summary plus the value on likely-cancelled lines.

    The added column is for review only; official totals are not reduced.
    """

    flagged = pairs.groupby("CustomerID")["Value"].sum()
    by_segment = (
        customers.set_index("CustomerID")["Segment"]
        .to_frame()
        .join(flagged)
        .groupby("Segment")["Value"]
        .sum()
    )

    order = {name: position for position, name in enumerate(SEGMENTS)}
    table = summary.sort_values("Segment", key=lambda s: s.map(order))

    return table.assign(
        LikelyCancelledValue=table["Segment"].map(by_segment).fillna(0.0)
    ).reset_index(drop=True)


def review_candidates(customers, pairs, threshold=EXCEPTIONAL_LINE_VALUE):
    """Customers with large likely-cancelled lines, largest value first."""

    large = pairs[pairs["Value"] >= threshold]
    flagged = large.groupby("CustomerID")["Value"].agg(["size", "sum"])
    flagged.columns = ["Lines", "FlaggedValue"]

    table = customers[["CustomerID", "Segment", "Monetary"]].merge(
        flagged, left_on="CustomerID", right_index=True
    )
    table["FlaggedSharePct"] = table["FlaggedValue"] / table["Monetary"] * 100

    return table.sort_values(
        ["FlaggedValue", "CustomerID"], ascending=[False, True]
    ).reset_index(drop=True)


# Customer 360


@dataclass
class CustomerProfile:

    customer_id: str
    record: pd.Series          # row of segmented_customers.csv
    purchases: pd.DataFrame    # with CancellationReview
    negatives: pd.DataFrame    # with CancellationReview
    pairs: pd.DataFrame        # likely matches of this customer
    gross_value: float
    invoices: int
    value_per_invoice: float
    units: int
    first_purchase: pd.Timestamp
    last_purchase: pd.Timestamp
    countries: list
    negative_value: float
    likely_value: float
    ambiguous_value: float
    monthly: pd.DataFrame
    products: pd.DataFrame


def build_profile(customer_id, customers, review, catalog, window):
    """Assemble one customer's history.

    review: ``CancellationReview`` for the full datasets.
    window: (first date, last date) of the observation period.
    """

    match = customers[customers["CustomerID"] == customer_id]

    if match.empty:
        raise KeyError(f"CustomerID {customer_id} is not a purchasing customer.")

    purchases = review.purchases[
        review.purchases["CustomerID"] == customer_id
    ].sort_values(["InvoiceDate", "InvoiceNo", "StockCode"])

    if purchases.empty:
        raise DataError(
            f"Customer {customer_id} is segmented but has no purchase lines."
        )

    negatives = review.negatives[
        review.negatives["CustomerID"] == customer_id
    ].sort_values(["InvoiceDate", "InvoiceNo", "StockCode"])

    likely = purchases[REVIEW_COLUMN] == LIKELY
    ambiguous = purchases[REVIEW_COLUMN] == AMBIGUOUS
    gross = float(purchases["TotalPrice"].sum())
    invoices = int(purchases["InvoiceNo"].nunique())

    monthly = monthly_trend(purchases, *window, window)
    flagged_by_month = (
        purchases[likely]
        .groupby(purchases.loc[likely, "InvoiceDate"].dt.strftime("%Y-%m"))
        ["TotalPrice"]
        .sum()
    )
    monthly["LikelyCancelled"] = (
        monthly["Month"].map(flagged_by_month).astype(float).fillna(0.0)
    )

    # "Frequently purchased" means present on the most invoices.
    products = product_performance(purchases, catalog).sort_values(
        ["Invoices", "Units", "StockCode"], ascending=[False, False, True]
    )

    return CustomerProfile(
        customer_id=customer_id,
        record=match.iloc[0],
        purchases=purchases,
        negatives=negatives,
        pairs=review.pairs[review.pairs["CustomerID"] == customer_id],
        gross_value=gross,
        invoices=invoices,
        value_per_invoice=gross / invoices,
        units=int(purchases["Quantity"].sum()),
        first_purchase=purchases["InvoiceDate"].min(),
        last_purchase=purchases["InvoiceDate"].max(),
        countries=sorted(purchases["Country"].unique()),
        negative_value=absolute_negative_value(negatives),
        likely_value=float(purchases.loc[likely, "TotalPrice"].sum()),
        ambiguous_value=float(purchases.loc[ambiguous, "TotalPrice"].sum()),
        monthly=monthly,
        products=products,
    )


def review_notice(profile, threshold=EXCEPTIONAL_LINE_VALUE):
    """A notice proportionate to the case, or ``None``.

    Returns (level, message) with level "warning", "info" or "note".
    """

    large = profile.pairs[profile.pairs["Value"] >= threshold]

    if not large.empty:
        value = large["Value"].sum()
        share = _percent(value, profile.gross_value)

        return "warning", (
            f"Review before use. {len(large)} large purchase line(s) of this "
            f"customer have a likely matching cancellation: £{value:,.2f}, "
            f"{share:.1f}% of their historical gross value. The segment, RFM "
            "values and totals shown here still include these lines. Do not "
            "treat this customer as verified loyal or profitable."
        )

    large_ambiguous = profile.purchases[
        (profile.purchases[REVIEW_COLUMN] == AMBIGUOUS)
        & (profile.purchases["TotalPrice"] >= threshold)
    ]

    if not large_ambiguous.empty:
        return "info", (
            f"{len(large_ambiguous)} large purchase line(s) have possible but "
            "ambiguous cancellations. They are not treated as cancelled."
        )

    if profile.likely_value or profile.ambiguous_value:
        return "note", (
            f"Smaller cancellation matches exist: £{profile.likely_value:,.2f} "
            f"of purchases with a likely match and "
            f"£{profile.ambiguous_value:,.2f} with ambiguous candidates."
        )

    return None


def profile_export(profile):
    """The selected customer's profile as Field/Value rows.

    Field names state the time basis so they cannot be mistaken for the 180-day
    prediction features.
    """

    record = profile.record

    fields = [
        ("CustomerID", profile.customer_id),
        ("Segment", record["Segment"]),
        ("Recency_FullPeriodDays", int(record["Recency"])),
        ("Frequency_FullPeriodInvoices", int(record["Frequency"])),
        ("Monetary_FullPeriodGrossGBP", round(float(record["Monetary"]), 4)),
        ("GrossPurchaseValueGBP", round(profile.gross_value, 4)),
        ("PurchaseInvoices", profile.invoices),
        ("ValuePerInvoiceGBP", round(profile.value_per_invoice, 4)),
        ("UnitsPurchased", profile.units),
        ("FirstPurchase", f"{profile.first_purchase:%Y-%m-%d %H:%M}"),
        ("LastPurchase", f"{profile.last_purchase:%Y-%m-%d %H:%M}"),
        ("Countries", "; ".join(profile.countries)),
        ("AbsoluteNegativeValueGBP", round(profile.negative_value, 4)),
        ("PurchaseValueWithLikelyCancellationGBP",
         round(profile.likely_value, 4)),
        ("PurchaseValueWithAmbiguousCancellationGBP",
         round(profile.ambiguous_value, 4)),
        ("RetentionPriority_Heuristic", record["Retention_Priority"]),
        ("MarketingObjective", record["Marketing_Objective"]),
        ("SuggestedAction_Proposed", record["Marketing_Action"]),
    ]

    notice = review_notice(profile)

    if notice:
        fields.append(("CancellationReviewNote", notice[1]))

    return pd.DataFrame(fields, columns=["Field", "Value"])

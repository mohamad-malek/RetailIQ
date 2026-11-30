"""Transparent review of purchase lines that may have been cancelled later.

The dataset does not link a cancellation invoice to the purchase it reverses,
so a link can only be inferred. A purchase line is a *candidate* for a negative
line when all of the following hold:

1. same CustomerID,
2. same StockCode,
3. same UnitPrice (compared to 4 decimal places),
4. purchased quantity equals the absolute negative quantity,
5. the purchase is not later than the negative line.

A pair is reported as a **likely match** only when it is mutually unique: the
negative line has exactly one candidate purchase, and that purchase is a
candidate for exactly one negative line. Everything else that has candidates is
**ambiguous** and is never paired. This makes double-matching impossible.

Known limitations (also shown in the dashboard):

* Partial returns, split returns and price adjustments are not matched.
* Returns of items bought before the observation window cannot be matched.
* A likely match is an inference, not a confirmed cancellation.
* There is no time limit; the lag in days is reported for judgement.

The review is retrospective. It must not be used as a feature for historical
predictions, because it relies on events that happen after the purchase.

The official analytical totals are never changed by this module.
"""

from dataclasses import dataclass

import pandas as pd


REVIEW_COLUMN = "CancellationReview"

LIKELY = "Likely match"
AMBIGUOUS = "Ambiguous"
NO_MATCH = "No match"

STATUSES = [LIKELY, AMBIGUOUS, NO_MATCH]

# Purchase lines at or above this value are highlighted as exceptional when a
# likely matching cancellation exists. In this dataset about 99.9% of purchase
# lines are below £850, so £1,000 isolates unusually large lines.

EXCEPTIONAL_LINE_VALUE = 1000.0

MATCH_KEYS = ["CustomerID", "StockCode", "_price", "_quantity"]

PAIR_COLUMNS = [
    "CustomerID",
    "Country",
    "StockCode",
    "Description",
    "Quantity",
    "UnitPrice",
    "Value",
    "PurchaseInvoice",
    "PurchaseDate",
    "CancellationInvoice",
    "CancellationDate",
    "LagDays",
]


@dataclass
class CancellationReview:
    """Result of the review.

    purchases: input purchases plus the ``CancellationReview`` column.
    negatives: input negative-transaction lines plus the same column.
    pairs: one row per likely match, indexed by the purchase row label.
    """

    purchases: pd.DataFrame
    negatives: pd.DataFrame
    pairs: pd.DataFrame


def _match_frame(frame, quantity_sign):
    """Keep only the columns needed for matching, with normalised keys."""

    return pd.DataFrame({
        "CustomerID": frame["CustomerID"],
        "StockCode": frame["StockCode"],
        "_price": frame["UnitPrice"].round(4),
        "_quantity": frame["Quantity"] * quantity_sign,
        "_time": frame["InvoiceDate"],
        "_row": frame.index,
    })


def review_cancellations(purchases, negatives):
    """Classify purchase and negative lines; inputs are not modified."""

    if not (purchases.index.is_unique and negatives.index.is_unique):
        raise ValueError("Transaction row labels must be unique.")

    sold = _match_frame(purchases[purchases["Quantity"] > 0], 1)
    reversed_lines = _match_frame(negatives[negatives["Quantity"] < 0], -1)

    candidates = sold.merge(
        reversed_lines, on=MATCH_KEYS, suffixes=("_purchase", "_negative")
    )
    candidates = candidates[
        candidates["_time_purchase"] <= candidates["_time_negative"]
    ]

    # Number of candidate partners on each side of every candidate pair.
    per_purchase = candidates.groupby("_row_purchase")["_row_purchase"]
    per_negative = candidates.groupby("_row_negative")["_row_negative"]

    unique = candidates[
        (per_purchase.transform("size") == 1)
        & (per_negative.transform("size") == 1)
    ]

    purchase_status = pd.Series(NO_MATCH, index=purchases.index)
    purchase_status.loc[candidates["_row_purchase"].unique()] = AMBIGUOUS
    purchase_status.loc[unique["_row_purchase"]] = LIKELY

    negative_status = pd.Series(NO_MATCH, index=negatives.index)
    negative_status.loc[candidates["_row_negative"].unique()] = AMBIGUOUS
    negative_status.loc[unique["_row_negative"]] = LIKELY

    return CancellationReview(
        purchases=purchases.assign(**{REVIEW_COLUMN: purchase_status}),
        negatives=negatives.assign(**{REVIEW_COLUMN: negative_status}),
        pairs=_build_pairs(purchases, negatives, unique),
    )


def _build_pairs(purchases, negatives, unique):

    sold = purchases.loc[unique["_row_purchase"]]
    reversed_lines = negatives.loc[unique["_row_negative"]]

    cancellation_date = reversed_lines["InvoiceDate"].to_numpy()

    pairs = pd.DataFrame({
        "CustomerID": sold["CustomerID"],
        "Country": sold["Country"],
        "StockCode": sold["StockCode"],
        "Description": sold["Description"],
        "Quantity": sold["Quantity"],
        "UnitPrice": sold["UnitPrice"],
        "Value": sold["TotalPrice"],
        "PurchaseInvoice": sold["InvoiceNo"],
        "PurchaseDate": sold["InvoiceDate"],
        "CancellationInvoice": reversed_lines["InvoiceNo"].to_numpy(),
        "CancellationDate": cancellation_date,
    }, index=sold.index)

    pairs["LagDays"] = (
        pairs["CancellationDate"].dt.normalize()
        - pairs["PurchaseDate"].dt.normalize()
    ).dt.days

    return pairs[PAIR_COLUMNS].sort_values(
        ["Value", "PurchaseDate"], ascending=[False, True]
    )


def exceptional_pairs(pairs, purchases, threshold=EXCEPTIONAL_LINE_VALUE):
    """Likely-matched pairs for large purchase lines within ``purchases``.

    ``purchases`` is usually a filtered subset; pairs are selected by the
    purchase line, even if the cancellation falls outside the filtered dates.
    """

    selected = pairs[pairs.index.isin(purchases.index)]

    return selected[selected["Value"] >= threshold]


def status_breakdown(negatives):
    """Line count and absolute value of negative lines per review status."""

    grouped = negatives.groupby(REVIEW_COLUMN)["TotalPrice"]

    return pd.DataFrame({
        "Status": STATUSES,
        "Lines": grouped.size().reindex(STATUSES, fill_value=0).to_numpy(),
        "AbsoluteValue": (
            -grouped.sum().reindex(STATUSES, fill_value=0.0)
        ).to_numpy(),
    })

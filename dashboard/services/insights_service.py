"""Deterministic, descriptive insights computed from the selected data.

Each insight restates a fact found in the filtered tables. None of them claims
a cause, a forecast or a campaign effect. Text is returned unformatted; the
view is responsible for escaping it.
"""

from dataclasses import dataclass

import pandas as pd

from components.metrics import format_currency
from services.cancellation_service import (
    AMBIGUOUS,
    EXCEPTIONAL_LINE_VALUE,
    LIKELY,
    REVIEW_COLUMN,
    exceptional_pairs,
)
from services.purchase_service import product_label


@dataclass(frozen=True)
class Insight:
    title: str
    text: str


def month_name(month):

    return pd.Period(month, freq="M").strftime("%B %Y")


def leading_market(markets):

    top = markets.iloc[0]

    return Insight(
        "Leading market",
        f"{top['Country']} has the highest gross purchase value: "
        f"{format_currency(top['GrossValue'])} "
        f"({top['SharePct']:.1f}% of the selection).",
    )


def market_concentration(markets):

    if len(markets) == 1:
        return Insight(
            "Market concentration",
            f"All selected purchase value comes from {markets.iloc[0]['Country']}, "
            "so markets cannot be compared under the current filters.",
        )

    leading = markets["SharePct"].iloc[0]
    shown = min(3, len(markets))
    combined = markets["SharePct"].head(shown).sum()

    lead_in = (
        "A single market accounts for most of the value. "
        if leading >= 50
        else "No single market accounts for half of the value. "
    )

    scope = (
        f"The top {shown} of {len(markets)} markets"
        if len(markets) > shown
        else f"All {shown} selected markets"
    )

    return Insight(
        "Market concentration",
        f"{lead_in}The largest holds {leading:.1f}%. "
        f"{scope} hold {combined:.1f}%.",
    )


def leading_product(products, catalog):

    top = products.iloc[0]

    text = (
        f"{product_label(top['StockCode'], catalog)} leads with "
        f"{format_currency(top['GrossValue'])} "
        f"({top['SharePct']:.1f}% of the selection)."
    )

    if top["LikelyCancelledValue"] > 0:
        text += (
            f" Of this, {format_currency(top['LikelyCancelledValue'])} is on "
            "lines with a likely matching cancellation."
        )

    return Insight("Leading product", text)


def peak_period(monthly):

    active = monthly[monthly["GrossValue"] > 0]
    peak = active.loc[active["GrossValue"].idxmax()]

    if len(monthly) == 1:
        text = (
            f"The selection covers one month, {month_name(peak['Month'])}, "
            f"with {format_currency(peak['GrossValue'])}."
        )
    else:
        text = (
            f"{month_name(peak['Month'])} has the highest monthly gross "
            f"purchase value: {format_currency(peak['GrossValue'])}."
        )

    if peak["Partial"]:
        text += (
            f" This is a partial month ({peak['DaysCovered']} of "
            f"{peak['DaysInMonth']} days)."
        )

    return Insight("Peak purchase period", text)


def largest_purchase(purchases, pairs, catalog):
    """The largest single line and what the cancellation review says about it."""

    line = purchases.loc[purchases["TotalPrice"].idxmax()]

    text = (
        f"{format_currency(line['TotalPrice'])} for "
        f"{product_label(line['StockCode'], catalog)}, customer "
        f"{line['CustomerID']}, on {line['InvoiceDate']:%d %b %Y}."
    )

    status = line.get(REVIEW_COLUMN)

    if status == LIKELY:
        pair = pairs.loc[line.name]
        when = (
            "the same day"
            if pair["LagDays"] == 0
            else f"{pair['LagDays']} day(s) later"
        )
        text += (
            f" A likely matching cancellation ({pair['CancellationInvoice']}) "
            f"was recorded {when}."
        )
    elif status == AMBIGUOUS:
        text += " Possible cancellations exist, but the match is ambiguous."
    else:
        text += " No matching cancellation was found."

    return Insight("Largest purchase line", text)


def cancellation_exposure(purchases, pairs):

    flagged = exceptional_pairs(pairs, purchases)
    threshold = format_currency(EXCEPTIONAL_LINE_VALUE)

    if flagged.empty:
        text = (
            f"No selected purchase line of {threshold} or more has a likely "
            "matching cancellation."
        )
    else:
        share = flagged["Value"].sum() / purchases["TotalPrice"].sum() * 100
        text = (
            f"{len(flagged)} purchase line(s) of {threshold} or more have a "
            f"likely matching cancellation, totalling "
            f"{format_currency(flagged['Value'].sum())} ({share:.1f}% of the "
            "selected gross value). The totals still include them."
        )

    return Insight("Large lines with a likely cancellation match", text)


def purchase_insights(purchases, monthly, markets, products, pairs, catalog):
    """All insights for a selection; empty when nothing was purchased."""

    if purchases.empty:
        return []

    return [
        leading_market(markets),
        leading_product(products, catalog),
        peak_period(monthly),
        market_concentration(markets),
        largest_purchase(purchases, pairs, catalog),
        cancellation_exposure(purchases, pairs),
    ]

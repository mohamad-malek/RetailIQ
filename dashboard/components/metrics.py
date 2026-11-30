"""Number formatting and KPI cards."""

import streamlit as st


def format_currency(value):

    sign = "-" if value < 0 else ""

    return f"{sign}£{abs(value):,.2f}"


def format_compact_currency(value):

    if abs(value) >= 1_000_000:
        return f"£{value / 1_000_000:.2f}M"

    if abs(value) >= 1_000:
        return f"£{value / 1_000:.2f}K"

    return format_currency(value)


def format_count(value):

    return f"{value:,.0f}"


def format_days(value):

    return f"{value:,.0f} {'day' if value == 1 else 'days'}"


def format_p_value(value):
    """Scientific notation for very small p-values, four decimals otherwise."""

    return f"{value:.2e}" if value < 0.001 else f"{value:.4f}"


def metric_card(label, value, description=None, icon=None):

    st.metric(
        label=label,
        value=value,
        icon=icon,
        border=True,
        help=description,
        height="stretch",
    )


def metric_row(cards, per_row=4):
    """Render ``metric_card`` argument dicts in equal-width rows."""

    for first in range(0, len(cards), per_row):
        columns = st.columns(per_row)

        for column, card in zip(columns, cards[first:first + per_row]):
            with column:
                metric_card(**card)

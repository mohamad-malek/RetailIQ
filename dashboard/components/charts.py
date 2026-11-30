"""Shared Plotly styling and chart builders."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.theme import FLAGGED, NEUTRAL, PRIMARY


GRID_COLOR = "rgba(128, 128, 128, 0.18)"
TICK_SIZE = 13
TRANSPARENT = "rgba(0, 0, 0, 0)"

PLOTLY_CONFIG = {
    "displaylogo": False,
    "scrollZoom": False,
    "responsive": True,
    "modeBarButtonsToRemove": ["lasso2d", "select2d"],
}


def style_figure(fig, height=350, show_legend=True):
    """Apply the shared layout, font, axis and grid settings to ``fig``."""

    fig.update_layout(
        height=height,
        font=dict(size=14),
        margin=dict(l=8, r=8, t=28, b=8),
        paper_bgcolor=TRANSPARENT,
        plot_bgcolor=TRANSPARENT,
        showlegend=show_legend,
        legend=dict(title_text="", font=dict(size=13)),
        hoverlabel=dict(font_size=13),
        uniformtext=dict(minsize=11, mode="hide"),
    )

    # Text colours are left to Streamlit's theme template, so they follow a
    # theme switch; only sizes are set here.
    axis_style = dict(
        gridcolor=GRID_COLOR,
        tickfont=dict(size=TICK_SIZE),
        title_font=dict(size=TICK_SIZE),
        automargin=True,
    )

    fig.update_xaxes(**axis_style)
    fig.update_yaxes(**axis_style)

    return fig


def render_chart(fig, key, height=350, show_legend=True):

    # All styling must happen before the figure is sent to the browser.
    style_figure(fig, height=height, show_legend=show_legend)

    st.plotly_chart(
        fig,
        key=key,
        theme="streamlit",
        width="stretch",
        config=PLOTLY_CONFIG,
    )


def monthly_bar_chart(
    monthly, value_column, value_label, value_format=",.0f",
    prefix="", color=PRIMARY, flagged_column=None,
):
    """Monthly bars; partial months are hatched and labelled on hover.

    monthly needs the columns Month ("YYYY-MM"), ``value_column``, Partial,
    DaysCovered and DaysInMonth. ``flagged_column`` optionally shows the part
    of each bar that sits on likely-cancelled lines; bar totals are unchanged.
    """

    notes = [
        f"Partial month: {covered} of {days} days" if partial else "Full month"
        for partial, covered, days in zip(
            monthly["Partial"], monthly["DaysCovered"], monthly["DaysInMonth"]
        )
    ]
    months = [
        pd.Period(month, freq="M").strftime("%b %Y")
        for month in monthly["Month"]
    ]
    shapes = ["/" if partial else "" for partial in monthly["Partial"]]

    if flagged_column is None:
        series = [(value_label, monthly[value_column], color)]
    else:
        series = [
            (
                "No likely cancellation",
                monthly[value_column] - monthly[flagged_column],
                color,
            ),
            ("Likely cancellation match", monthly[flagged_column], FLAGGED),
        ]

    fig = go.Figure()

    for name, values, series_color in series:
        fig.add_bar(
            x=months,
            y=values,
            name=name,
            customdata=notes,
            marker=dict(
                color=series_color,
                pattern=dict(shape=shapes, fillmode="overlay", solidity=0.35),
            ),
            hovertemplate=(
                f"%{{x}}<br>{name}: {prefix}%{{y:{value_format}}}"
                "<br>%{customdata}<extra></extra>"
            ),
        )

    # Categories (not a date axis) keep bar widths sensible for any range.
    fig.update_xaxes(type="category")
    fig.update_yaxes(tickprefix=prefix, rangemode="tozero")
    fig.update_layout(barmode="stack", legend=dict(orientation="h", y=1.12, x=0))

    return fig


def share_comparison_chart(segments):
    """Customer share against purchase-value share for each segment.

    segments needs Segment, Customer_Share and Monetary_Share (percentages).
    """

    fig = go.Figure()

    for column, name, color in [
        ("Customer_Share", "Customer share", NEUTRAL),
        ("Monetary_Share", "Purchase-value share", PRIMARY),
    ]:
        fig.add_bar(
            y=segments["Segment"],
            x=segments[column],
            name=name,
            orientation="h",
            marker_color=color,
            texttemplate="%{x:.1f}%",
            textposition="outside",
            cliponaxis=False,
            hovertemplate=f"%{{y}}<br>{name}: %{{x:.2f}}%<extra></extra>",
        )

    largest = segments[["Customer_Share", "Monetary_Share"]].max().max()

    fig.update_layout(
        barmode="group",
        legend=dict(orientation="h", y=1.12, x=0),
    )
    # Leave room for the label beyond the longest bar.
    fig.update_xaxes(range=[0, largest * 1.12], ticksuffix="%")
    fig.update_yaxes(autorange="reversed")

    return fig


def ranked_bar_chart(labels, series, hover_text, prefix=""):
    """Ranked horizontal bars. series: list of (name, values, colour)."""

    fig = go.Figure()

    for name, values, color in series:
        fig.add_bar(
            y=labels,
            x=values,
            name=name,
            orientation="h",
            marker_color=color,
            customdata=hover_text,
            hovertemplate="%{customdata}<extra></extra>",
        )

    fig.update_layout(
        barmode="stack",
        yaxis=dict(autorange="reversed", type="category"),
        xaxis_tickprefix=prefix,
        legend=dict(orientation="h", y=1.1, x=0),
    )

    return fig

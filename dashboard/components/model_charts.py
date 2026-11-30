"""Charts of stored historical test predictions, shared by the prediction
and model evaluation pages."""

import numpy as np
import plotly.graph_objects as go

from components.theme import MODEL_COLORS, NEUTRAL
from services.prediction_service import MODEL_COLUMNS, TARGET


SHORT_NAMES = {
    "Median Baseline": "Median baseline",
    "Multiple Linear Regression": "Linear regression",
    "Random Forest": "Random forest",
}

# Values labelled on the logarithmic axes, plotted at log10(1 + value).
LOG_TICKS = [0, 10, 100, 1_000, 10_000, 100_000]


def actual_vs_predicted(test, model, logarithmic):

    actual = test[TARGET]
    predicted = test[MODEL_COLUMNS[model]]

    def scale(values):
        return np.log10(1 + values) if logarithmic else values

    fig = go.Figure()
    fig.add_trace(go.Scattergl(
        x=scale(actual),
        y=scale(predicted),
        mode="markers",
        name="Test customers",
        marker=dict(color=MODEL_COLORS[model], size=5, opacity=0.5),
        customdata=np.column_stack([test["CustomerID"], actual, predicted]),
        hovertemplate=(
            "Customer %{customdata[0]}<br>"
            "Actual: £%{customdata[1]:,.2f}<br>"
            "Predicted: £%{customdata[2]:,.2f}<extra></extra>"
        ),
    ))

    top = float(scale(max(actual.max(), predicted.max())))
    fig.add_trace(go.Scatter(
        x=[0, top],
        y=[0, top],
        mode="lines",
        name="Perfect prediction",
        line=dict(color=NEUTRAL, dash="dash"),
        hoverinfo="skip",
    ))

    fig.update_layout(
        xaxis_title="Actual 90-day gross value",
        yaxis_title="Predicted",
        legend=dict(orientation="h", y=1.1, x=0),
    )

    if logarithmic:
        ticks = dict(
            tickvals=[float(np.log10(1 + v)) for v in LOG_TICKS],
            ticktext=[f"£{v:,.0f}" for v in LOG_TICKS],
        )
        fig.update_xaxes(**ticks)
        fig.update_yaxes(**ticks)
    else:
        fig.update_xaxes(tickprefix="£")
        fig.update_yaxes(tickprefix="£")

    return fig


def error_histogram(test, model):
    """Errors between the 1st and 99th percentile, and how many are outside."""

    error = test[MODEL_COLUMNS[model]] - test[TARGET]
    low, high = error.quantile([0.01, 0.99])
    central = error[error.between(low, high)]

    fig = go.Figure(go.Histogram(
        x=central,
        nbinsx=60,
        marker_color=MODEL_COLORS[model],
        hovertemplate="Error £%{x}<br>Customers: %{y}<extra></extra>",
    ))
    fig.update_layout(
        xaxis_title="Predicted − actual",
        yaxis_title="Customers",
        xaxis_tickprefix="£",
    )
    fig.add_vline(x=0, line_dash="dash", line_color=NEUTRAL)

    return fig, len(error) - len(central), error

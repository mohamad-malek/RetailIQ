"""Predictive Intelligence: historical test results and a simulator."""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from components.layout import page_header, show_data_error
from services.cancellation_service import EXCEPTIONAL_LINE_VALUE
from services.data_service import (
    DataError,
    load_model_results,
    load_predictions,
    load_reviewed_transactions,
    load_training_data,
)
from services.prediction_service import (
    FORECAST_DAYS,
    LOOKBACK_DAYS,
    PredictionArtifact,
    evaluation_windows,
    load_artifact,
)
from views import (
    prediction_history,
    prediction_performance,
    prediction_simulator,
)


@dataclass
class PredictionData:

    artifact: PredictionArtifact
    metrics: pd.DataFrame       # model_comparison.csv
    test: pd.DataFrame          # test_predictions.csv
    training: pd.DataFrame      # prediction_train.csv
    windows: pd.DataFrame
    large_cancelled: pd.DataFrame


def large_cancelled_lines(pairs, windows):
    """Large likely-cancelled purchases that fall inside each cohort's dates.

    Disclosure only: cancellation information is never a model input.
    """

    large = pairs[pairs["Value"] >= EXCEPTIONAL_LINE_VALUE]
    rows = []

    for window in windows.itertuples():
        inside = large[
            (large["PurchaseDate"] >= window.HistoryStart)
            & (large["PurchaseDate"] < window.TargetEnd)
        ]
        rows.append({
            "Cohort": window.Cohort,
            "Lines": len(inside),
            "Value": float(inside["Value"].sum()),
        })

    return pd.DataFrame(rows).set_index("Cohort")


def load_prediction_data():

    artifact = load_artifact()
    windows = evaluation_windows(artifact)

    return PredictionData(
        artifact=artifact,
        metrics=load_model_results(),
        test=load_predictions(),
        training=load_training_data(),
        windows=windows,
        large_cancelled=large_cancelled_lines(
            load_reviewed_transactions().pairs, windows
        ),
    )


def render():

    page_header(
        "BUSINESS INTELLIGENCE",
        "Predictive Intelligence",
        f"Estimating gross purchase value in the next {FORECAST_DAYS} days "
        f"from the previous {LOOKBACK_DAYS} days of purchasing.",
    )

    try:
        data = load_prediction_data()
    except DataError as error:
        show_data_error(error)
        return

    st.caption(
        ":material/history: Built and tested on 2010–2011 data. Estimates are "
        "of gross purchase value, not net revenue, profit, churn or lifetime "
        "value."
    )

    performance_tab, history_tab, simulator_tab = st.tabs([
        ":material/analytics: Model Performance",
        ":material/table_view: Historical Test Explorer",
        ":material/tune: Prediction Simulator",
    ])

    with performance_tab:
        prediction_performance.render(data)

    with history_tab:
        prediction_history.render(data)

    with simulator_tab:
        prediction_simulator.render(data)

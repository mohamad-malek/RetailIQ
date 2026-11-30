"""Historical test performance of the three models."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.model_charts import (
    SHORT_NAMES,
    actual_vs_predicted,
    error_histogram,
)
from components.layout import panel, section_header
from components.metrics import format_count, format_currency, metric_row
from components.tables import money_column, share_column
from components.theme import MODEL_COLORS
from services.cancellation_service import EXCEPTIONAL_LINE_VALUE
from services.prediction_service import (
    DEFAULT_MODEL,
    MODEL_COLUMNS,
    cohort_facts,
    error_summary,
)


def render_windows(data):

    section_header(
        "Chronological Training and Testing Windows",
        "Features use the history window, including its first day and "
        "excluding the cutoff day. The outcome window includes the cutoff day "
        "and excludes its end date.",
    )

    facts = cohort_facts(data.training, data.test)
    table = data.windows.copy()

    for column in ["HistoryStart", "Cutoff", "TargetEnd"]:
        table[column] = table[column].dt.strftime("%d %b %Y")

    table["Customers"] = [facts["train_customers"], facts["test_customers"]]
    table["NoPurchasePct"] = [
        facts["train_zero_pct"], facts["test_zero_pct"]
    ]

    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "HistoryStart": "History start (included)",
            "Cutoff": "Cutoff: history ends before, outcome starts on",
            "TargetEnd": "Outcome end (excluded)",
            "Customers": st.column_config.NumberColumn(format="%,d"),
            "NoPurchasePct": share_column("With no outcome purchase"),
        },
    )


def render_headline(data):

    metrics = data.metrics
    best = metrics.loc[metrics["MAE"].idxmin()]

    section_header(
        "Historical Test Performance",
        "Exported results on the test cohort. MAE and RMSE are in pounds; "
        "lower is better. R² closer to 1 is better.",
    )

    metric_row([
        dict(
            label="Best Observed by Test MAE",
            value=SHORT_NAMES.get(best["Model"], best["Model"]),
            description=best["Model"],
            icon=":material/trophy:",
        ),
        dict(label="Test MAE", value=format_currency(best["MAE"])),
        dict(label="Test RMSE", value=format_currency(best["RMSE"])),
        dict(label="Test R²", value=f"{best['R2']:.3f}"),
    ])

    st.dataframe(
        metrics.sort_values("MAE"),
        hide_index=True,
        column_config={
            "MAE": money_column("MAE"),
            "RMSE": money_column("RMSE"),
            "R2": st.column_config.NumberColumn("R²", format="%.3f"),
        },
    )


def render_comparison(data):

    metrics = data.metrics.set_index("Model").loc[list(MODEL_COLUMNS)]
    labels = [SHORT_NAMES[name] for name in metrics.index]
    colors = [MODEL_COLORS[name] for name in metrics.index]

    charts = [
        ("MAE", "Mean Absolute Error", "£", "£%{y:,.2f}"),
        ("RMSE", "Root Mean Squared Error", "£", "£%{y:,.2f}"),
        ("R2", "R²", "", "%{y:.3f}"),
    ]

    for column, (metric, title, prefix, value) in zip(st.columns(3), charts):
        with column, panel(title):
            fig = go.Figure(go.Bar(
                x=labels,
                y=metrics[metric],
                marker_color=colors,
                hovertemplate=f"%{{x}}<br>{value}<extra></extra>",
            ))
            fig.update_yaxes(tickprefix=prefix)
            render_chart(
                fig, key=f"pi_{metric}", height=280, show_legend=False
            )

    facts = cohort_facts(data.training, data.test)
    st.caption(
        "The median baseline predicts £0 for every customer, because "
        f"{facts['train_zero_pct']:.1f}% of training customers bought nothing "
        "in their outcome window, so the median outcome is £0."
    )


def render_diagnostics(data):

    section_header(
        "Where the Models Miss",
        "Each point or bar comes from the stored historical test predictions.",
    )

    model = st.segmented_control(
        "Model",
        list(MODEL_COLUMNS),
        default=DEFAULT_MODEL,
        required=True,
        key="pi_diagnostic_model",
        persist_state="session",
    )

    left, right = st.columns(2)

    with left, panel("Actual vs. Predicted"):
        logarithmic = st.toggle(
            "Logarithmic scale", value=True, key="pi_log_scale",
            persist_state="session",
        )
        render_chart(
            actual_vs_predicted(data.test, model, logarithmic),
            key="pi_scatter",
            height=400,
        )

    with right, panel("Prediction Error Distribution"):
        fig, outside, error = error_histogram(data.test, model)
        render_chart(fig, key="pi_errors", height=400, show_legend=False)
        st.caption(
            f"Central 98% shown. {outside} customers lie outside this range; "
            f"errors run from {format_currency(error.min())} to "
            f"{format_currency(error.max())}. Negative means under-predicted."
        )

    st.dataframe(
        error_summary(data.test),
        hide_index=True,
        column_config={
            "MeanAbsoluteError": money_column("Mean absolute error"),
            "MedianAbsoluteError": money_column("Median absolute error"),
            "P90AbsoluteError": money_column("90% of errors below"),
            "MaxAbsoluteError": money_column("Largest error"),
            "OverPredictedPct": share_column("Over-predicted"),
            "UnderPredictedPct": share_column("Under-predicted"),
        },
    )


def render_limitations(data):

    facts = cohort_facts(data.training, data.test)
    training = data.large_cancelled.loc["Training"]
    testing = data.large_cancelled.loc["Testing"]

    with st.container(border=True):
        section_header("How to Read These Results", icon=":material/info:")
        st.markdown(
            f"""
- **The ranking is not independently validated.** The models were compared, and
  the default chosen, on the same single test cohort. No further unseen data
  confirms that one model is better.
- **The cohorts are not independent customers:**
  {format_count(facts['shared_customers'])} of
  {format_count(facts['test_customers'])} test customers also appear in
  training.
- **The two periods differ.** The average actual outcome was
  {format_currency(facts['test_mean_target'])} in testing and
  {format_currency(facts['train_mean_target'])} in training.
- **Large purchases with a likely matching cancellation are inside the data:**
  {training['Lines']:.0f} line(s) worth {format_currency(training['Value'])} in
  the training dates and {testing['Lines']:.0f} line(s) worth
  {format_currency(testing['Value'])} in the testing dates (lines of
  {format_currency(EXCEPTIONAL_LINE_VALUE)} or more). The models were not
  changed.
- **Not every customer is covered.** A customer needs at least one purchase in
  the history window to receive an estimate.
- **Hypothesis tests and sensitivity analysis** are on the Model Evaluation
  page.
"""
        )


def render(data):

    render_windows(data)
    render_headline(data)
    render_comparison(data)
    render_diagnostics(data)
    render_limitations(data)

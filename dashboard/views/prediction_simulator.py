"""Prediction Simulator: real model inference on hypothetical inputs."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.layout import section_header
from components.metrics import format_currency
from components.tables import money_column
from components.theme import MODEL_COLORS
from services.prediction_service import (
    DEFAULT_MODEL,
    FORECAST_DAYS,
    LOOKBACK_DAYS,
    MODEL_COLUMNS,
    TrainingReference,
    error_summary,
    example_scenarios,
    input_errors,
    input_warnings,
    percentile_rank,
    predict,
    single_input,
)


KEYS = {
    "Recency": "sim_recency",
    "Frequency": "sim_frequency",
    "Monetary": "sim_monetary",
}


@st.cache_resource
def training_reference(training):

    return TrainingReference(training)


def default_inputs(reference):

    return {
        KEYS["Recency"]: int(round(reference.median["Recency"])),
        KEYS["Frequency"]: int(round(reference.median["Frequency"])),
        KEYS["Monetary"]: float(round(reference.median["Monetary"], 2)),
    }


def apply_inputs(values):

    for key, value in values.items():
        st.session_state[key] = value


def render_scenarios(data):

    st.markdown("**Examples from real training profiles**")

    with st.container(horizontal=True):
        for position, scenario in enumerate(example_scenarios(data.training)):
            st.button(
                scenario.name,
                key=f"sim_scenario_{position}",
                help=(
                    f"{scenario.description}. Recency {scenario.recency} days, "
                    f"{scenario.frequency} invoice(s), "
                    f"£{scenario.monetary:,.2f}."
                ),
                on_click=apply_inputs,
                args=({
                    KEYS["Recency"]: scenario.recency,
                    KEYS["Frequency"]: scenario.frequency,
                    KEYS["Monetary"]: scenario.monetary,
                },),
            )


def render_inputs(data, reference):
    """Input widgets; returns (recency, frequency, monetary, model)."""

    defaults = default_inputs(reference)

    for key, value in defaults.items():
        st.session_state.setdefault(key, value)

    section_header(
        "Inputs",
        f"All three describe the {LOOKBACK_DAYS} days before a cutoff date.",
        icon=":material/edit:",
    )
    render_scenarios(data)

    def position_note(feature, value):
        if value is None:
            return
        rank = percentile_rank(data.training, feature, value)
        st.caption(f"At or above {rank:.0f}% of training customers.")

    def training_help(feature, pattern):
        return (
            f"Training range {pattern.format(reference.minimum[feature])} to "
            f"{pattern.format(reference.maximum[feature])}, median "
            f"{pattern.format(reference.median[feature])}."
        )

    recency = st.number_input(
        "Recency: days from the last purchase to the cutoff",
        min_value=1, max_value=LOOKBACK_DAYS, step=1,
        key=KEYS["Recency"], persist_state="session",
        help=training_help("Recency", "{:,.0f}"),
    )
    position_note("Recency", recency)

    frequency = st.number_input(
        "Frequency: distinct purchase invoices",
        min_value=1, max_value=10_000, step=1,
        key=KEYS["Frequency"], persist_state="session",
        help=training_help("Frequency", "{:,.0f}"),
    )
    position_note("Frequency", frequency)

    monetary = st.number_input(
        "Monetary: gross purchase value (£)",
        min_value=0.01, max_value=10_000_000.0, step=50.0, format="%.2f",
        key=KEYS["Monetary"], persist_state="session",
        help=training_help("Monetary", "£{:,.2f}"),
    )
    position_note("Monetary", monetary)

    model = st.segmented_control(
        "Model",
        list(MODEL_COLUMNS),
        default=DEFAULT_MODEL,
        required=True,
        key="sim_model",
        persist_state="session",
        help="Linear regression is the default: lowest observed test MAE.",
    )

    st.button(
        "Reset to training medians",
        icon=":material/restart_alt:",
        on_click=apply_inputs,
        args=(defaults,),
        key="sim_reset",
    )

    return recency, frequency, monetary, model


def render_result(data, reference, recency, frequency, monetary, model):

    errors = input_errors(recency, frequency, monetary)

    if errors:
        for message in errors:
            st.error(message, icon=":material/error:")
        return

    predictions, raw = predict(
        data.artifact, single_input(recency, frequency, monetary)
    )
    estimate = predictions.iloc[0]

    st.badge(
        "Hypothetical model estimate", icon=":material/science:",
        color="orange",
    )
    st.metric(
        f"Estimated {FORECAST_DAYS}-Day Gross Value",
        format_currency(estimate[model]),
        border=True,
        help=(
            f"Estimated gross purchase value in the {FORECAST_DAYS} days after "
            "a cutoff, for the hypothetical inputs above. Not net revenue, "
            "profit or a forecast for a real, current customer."
        ),
    )
    st.caption(f"Model: {model}. Not a forecast for a real, current customer.")

    if raw.iloc[0][model] < 0:
        st.caption(
            f":material/content_cut: The raw model output was "
            f"{format_currency(raw.iloc[0][model])}. As in the original "
            "analysis, negative values are set to £0.00."
        )

    if model == "Median Baseline":
        st.caption(
            "The median baseline ignores the inputs and always predicts the "
            "median training outcome."
        )

    for message in input_warnings(recency, frequency, monetary, reference):
        st.warning(message, icon=":material/warning:")

    observed = error_summary(data.test).set_index("Model").loc[model]
    st.info(
        "Individual predictions can be far from what happens. On the "
        "historical test customers this model's median absolute error was "
        f"{format_currency(observed['MedianAbsoluteError'])}, 90% of errors "
        f"were below {format_currency(observed['P90AbsoluteError'])}, and the "
        f"largest was {format_currency(observed['MaxAbsoluteError'])}. These "
        "describe past errors; they are not a confidence interval for this "
        "estimate.",
        icon=":material/info:",
    )

    section_header("All Models for These Inputs")

    names = list(MODEL_COLUMNS)
    fig = go.Figure(go.Bar(
        y=names,
        x=[estimate[name] for name in names],
        orientation="h",
        marker_color=[MODEL_COLORS[name] for name in names],
        hovertemplate="%{y}<br>£%{x:,.2f}<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(tickprefix="£", rangemode="tozero")
    render_chart(fig, key="sim_chart", height=220, show_legend=False)

    st.dataframe(
        {
            "Model": names,
            "Estimate": [estimate[name] for name in names],
        },
        hide_index=True,
        column_config={"Estimate": money_column("Estimate (next 90 days)")},
    )


def render(data):

    reference = training_reference(data.training)

    section_header(
        "Try a Hypothetical Customer Profile",
        "The trained models run on your inputs. Nothing is retrained, and no "
        "full-period segmentation values are used.",
    )

    inputs_column, result_column = st.columns([1, 1.3], gap="medium")

    with inputs_column, st.container(border=True):
        recency, frequency, monetary, model = render_inputs(data, reference)

    with result_column, st.container(border=True):
        render_result(data, reference, recency, frequency, monetary, model)

"""Model Evaluation: clustering, prediction, hypothesis tests, sensitivity."""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from components.layout import key_findings, page_header, show_data_error
from components.metrics import format_currency, format_p_value
from services.cancellation_service import EXCEPTIONAL_LINE_VALUE
from services.customer_service import validate_customers
from services.data_service import (
    DataError,
    load_customers,
    load_reviewed_transactions,
    load_segmentation_artifact,
    load_segments,
    load_sensitivity_table,
    load_table,
)
from services.evaluation_service import cancellation_robustness, conclusions_hold
from views import (
    evaluation_clustering,
    evaluation_hypotheses,
    evaluation_prediction,
    evaluation_sensitivity,
)
from views.predictive_intelligence import PredictionData, load_prediction_data


@dataclass
class EvaluationData:

    # Clustering (notebook 04)
    cluster_evaluation: pd.DataFrame
    cluster_stability: pd.DataFrame
    candidate_profiles: pd.DataFrame
    cluster_sensitivity: pd.DataFrame
    segmentation: dict              # kmeans_model.joblib contents
    customers: pd.DataFrame
    summary: pd.DataFrame

    # Prediction and hypotheses (notebook 05)
    prediction: PredictionData
    rfm_hypotheses: pd.DataFrame
    model_hypothesis: pd.DataFrame
    prediction_sensitivity: pd.DataFrame

    # Dashboard cancellation review (not part of the official analysis)
    pairs: pd.DataFrame

    # Supplementary cancellation sensitivity analysis (notebook 06). None, with
    # the reason in robustness_error, when its exports cannot be read: the
    # official results are still shown.
    robustness: pd.DataFrame | None
    robustness_error: str | None


def load_robustness():
    """Supplementary summary and an error message (one of them is None)."""

    try:
        robustness = cancellation_robustness(
            load_sensitivity_table("scenario_summary.csv"),
            load_sensitivity_table("segmentation_comparison.csv"),
            load_sensitivity_table("predictive_model_comparison.csv"),
            load_sensitivity_table("hypothesis_comparison.csv"),
        )
    except (DataError, ValueError) as error:
        return None, str(error)

    return robustness, None


def load_evaluation_data():

    robustness, robustness_error = load_robustness()

    return EvaluationData(
        cluster_evaluation=load_table("cluster_evaluation.csv"),
        cluster_stability=load_table("cluster_stability.csv"),
        candidate_profiles=load_table("candidate_cluster_profiles.csv"),
        cluster_sensitivity=load_table("cluster_sensitivity.csv"),
        segmentation=load_segmentation_artifact(),
        customers=validate_customers(load_customers()),
        summary=load_segments(),
        prediction=load_prediction_data(),
        rfm_hypotheses=load_table("rfm_hypothesis_results.csv"),
        model_hypothesis=load_table("model_hypothesis_results.csv"),
        prediction_sensitivity=load_table("prediction_sensitivity.csv"),
        pairs=load_reviewed_transactions().pairs,
        robustness=robustness,
        robustness_error=robustness_error,
    )


def render_key_findings(data):
    """Headline results, each read from the exported tables."""

    scores = data.cluster_evaluation.set_index("K")
    metrics = data.prediction.metrics.set_index("Model")
    best = metrics["MAE"].idxmin()
    rfm = data.rfm_hypotheses
    h4 = data.model_hypothesis.iloc[0]
    supported = rfm[rfm["Decision"] == "Reject H0"]["Hypothesis"].tolist()

    key_findings("Key Findings", [
        f"**Four segments are a business-oriented compromise**, not the "
        f"statistical optimum: K = {int(scores['Silhouette'].idxmax())} has "
        f"the best silhouette ({scores['Silhouette'].max():.3f} against "
        f"{scores.loc[4, 'Silhouette']:.3f} for K = 4).",
        f"**{best} is the best observed model by test MAE** "
        f"({format_currency(metrics.loc[best, 'MAE'])}) on one historical "
        "test cohort; this is not independent validation.",
        f"**{', '.join(supported)} supported:** recency, frequency and "
        "monetary value are associated with next-90-day spending (largest "
        f"Holm-adjusted p = {format_p_value(rfm['Adjusted_P_Value'].max())}). "
        "Association, not causation.",
        f"**H4 not supported:** Random Forest did not achieve a lower error "
        f"than Linear Regression (p = {format_p_value(h4['P_Value'])}).",
        robustness_finding(data, best),
    ], icon=":material/summarize:")


def robustness_finding(data, best):
    """Key finding on the supplementary cancellation sensitivity analysis."""

    large = data.pairs[data.pairs["Value"] >= EXCEPTIONAL_LINE_VALUE]

    if data.robustness is None:
        return (
            "**Supplementary cancellation sensitivity results unavailable** "
            f"({data.robustness_error}). {len(large)} large purchase lines "
            "with a *likely* (not confirmed) cancellation match, "
            f"{format_currency(large['Value'].sum())}, remain in the official "
            "data."
        )

    rows = data.robustness.set_index("Scenario")
    a, b = rows.loc["A"], rows.loc["B"]
    verdict = (
        "main conclusions unchanged" if conclusions_hold(data.robustness, best)
        else "some conclusions differ; see Sensitivity & Limitations"
    )

    return (
        f"**Supplementary cancellation sensitivity: {verdict}.** Excluding "
        f"the {a['ExcludedLines']:,} large or all {b['ExcludedLines']:,} "
        "*likely* (not confirmed) cancelled purchase lines gives segment "
        f"agreement ARI {a['AdjustedRandIndex']:.3f} and "
        f"{b['AdjustedRandIndex']:.3f}. The official results remain the "
        "primary results."
    )


def render():

    page_header(
        "RESEARCH & VALIDATION",
        "Model Evaluation",
        "How well the segmentation and the prediction models hold up, what "
        "the hypothesis tests found, and where the results are limited.",
    )

    try:
        data = load_evaluation_data()
    except DataError as error:
        show_data_error(error)
        return

    st.caption(
        ":material/verified: Official results from the exported analysis "
        "tables. Figures recomputed by the dashboard are labelled and only "
        "used to check or describe them. No model is refitted."
    )

    render_key_findings(data)

    clustering_tab, prediction_tab, hypotheses_tab, sensitivity_tab = st.tabs([
        ":material/bubble_chart: Clustering",
        ":material/model_training: Prediction Models",
        ":material/functions: Hypothesis Tests",
        ":material/tune: Sensitivity & Limitations",
    ])

    with clustering_tab:
        evaluation_clustering.render(data)

    with prediction_tab:
        evaluation_prediction.render(data)

    with hypotheses_tab:
        evaluation_hypotheses.render(data)

    with sensitivity_tab:
        evaluation_sensitivity.render(data)

"""Prediction model evaluation tab."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.layout import panel, section_header
from components.metrics import format_count, format_currency, metric_row
from components.model_charts import actual_vs_predicted, error_histogram
from components.tables import count_column, money_column, share_column
from components.theme import MODEL_COLORS
from services.evaluation_service import (
    errors_by_outcome,
    feature_associations,
    forest_importance,
    linear_terms,
    model_overview,
)
from services.prediction_service import (
    DEFAULT_MODEL,
    FORECAST_DAYS,
    LOOKBACK_DAYS,
    MODEL_COLUMNS,
    cohort_facts,
)
from views.prediction_performance import render_windows


@st.cache_data
def cached_importance(_artifact, artifact_id):
    """Random Forest importances are recomputed over 300 trees on every call;
    cache them for the loaded artifact (``artifact_id`` = its identity)."""

    return forest_importance(_artifact)


def render_design(data):

    prediction = data.prediction
    facts = cohort_facts(prediction.training, prediction.test)
    windows = prediction.windows.set_index("Cohort")

    render_windows(prediction)

    st.markdown(
        f"""
- **Features:** Recency, Frequency and Monetary measured over the
  {LOOKBACK_DAYS} days before a cutoff date. **Target:** gross purchase value
  in the {FORECAST_DAYS} days from the cutoff; customers who bought nothing get
  £0.
- **Chronological split:** the models were fitted on the training cohort
  (cutoff {windows.loc['Training', 'Cutoff']:%d %b %Y}) and scored on the later
  testing cohort (cutoff {windows.loc['Testing', 'Cutoff']:%d %b %Y}). The
  training outcome window ends on the testing cutoff, so no testing outcome was
  seen during fitting.
- **No future information as a predictor:** features only use purchases dated
  before the cutoff. Cancellation-review flags, which look forward in time, are
  never used.
- **Same customers can appear twice:** {format_count(facts['shared_customers'])}
  of {format_count(facts['test_customers'])} test customers are also in the
  training cohort, with different windows.
"""
    )

    st.warning(
        "**Temporal testing is not independent new-customer validation.** The "
        "test shows how models fitted on an earlier period scored on a later "
        "period, largely for the same customer base. It does not show how they "
        "would perform for new customers, for other years or for another "
        "retailer. The model ranking was also decided on this one test cohort.",
        icon=":material/warning:",
    )


def render_performance(data):

    overview = model_overview(data.prediction.metrics)
    linear = overview.set_index("Model").loc[DEFAULT_MODEL]

    section_header(
        "Test Performance",
        "Exported MAE, RMSE and R² (model_comparison.csv). The two right-hand "
        "columns are derived from them.",
    )

    metric_row([
        dict(label="Linear MAE", value=format_currency(linear["MAE"]),
             icon=":material/straighten:"),
        dict(label="Linear RMSE", value=format_currency(linear["RMSE"])),
        dict(label="Linear R²", value=f"{linear['R2']:.3f}"),
        dict(
            label="MAE Below Baseline",
            value=f"{linear['MAEReductionPct']:.1f}%",
            description="Reduction of MAE compared with the Median Baseline.",
        ),
    ])

    st.dataframe(
        overview,
        hide_index=True,
        column_config={
            "MAE": money_column("MAE"),
            "RMSE": money_column("RMSE"),
            "R2": st.column_config.NumberColumn("R²", format="%.3f"),
            "MAEReductionPct": share_column("MAE below baseline", 1),
            "RMSEtoMAE": st.column_config.NumberColumn(
                "RMSE ÷ MAE", format="%.2f"
            ),
        },
    )

    ratios = overview.set_index("Model")["RMSEtoMAE"]
    facts = cohort_facts(data.prediction.training, data.prediction.test)

    left, right = st.columns(2)

    with left, st.container(border=True, height="stretch"):
        section_header("Why MAE Is the Primary Metric",
                       icon=":material/star:")
        st.markdown(
            f"""
- It is in pounds: the average size of an error for one customer.
- It treats every pound of error equally, so a handful of very large customers
  does not dominate it.
- RMSE squares errors first. Here RMSE is
  {ratios[DEFAULT_MODEL]:.1f} times MAE for linear regression, a sign that a
  few very large errors drive it. RMSE and R² are reported as secondary
  measures.
"""
        )

    with right, st.container(border=True, height="stretch"):
        section_header("Why the Median Baseline Predicts £0",
                       icon=":material/exposure_zero:")
        st.markdown(
            f"""
- The baseline predicts the training median for every customer.
- {facts['train_zero_pct']:.1f}% of training customers bought nothing in their
  outcome window, so more than half the outcomes are £0 and the median is £0.
- It is a reference point: a useful model must beat "predict nothing". Its R²
  is below zero because predicting £0 for everyone is worse than predicting the
  test mean.
"""
        )


def render_diagnostics(data):

    test = data.prediction.test

    section_header(
        "Residual Diagnostics",
        "From the stored test predictions. Error = predicted − actual; "
        "negative means under-predicted.",
    )

    model = st.segmented_control(
        "Model", list(MODEL_COLUMNS), default=DEFAULT_MODEL, required=True,
        key="me_model", persist_state="session",
    )

    left, right = st.columns(2)

    with left, panel("Actual vs. Predicted (log scale)"):
        render_chart(
            actual_vs_predicted(test, model, logarithmic=True),
            key="me_scatter", height=380,
        )

    with right, panel("Residual Distribution"):
        fig, outside, _ = error_histogram(test, model)
        render_chart(fig, key="me_residuals", height=380, show_legend=False)
        st.caption(f"Central 98% shown; {outside} customers lie outside.")

    st.dataframe(
        errors_by_outcome(test),
        hide_index=True,
        column_config={
            "Group": "Actual outcome",
            "Customers": count_column("Customers"),
            "MAE": money_column("MAE"),
            "MeanError": money_column("Mean error (bias)"),
            "PredictedZeroPct": share_column("Predicted £0", 1),
        },
    )
    st.caption(
        "Customers who bought nothing can only be over-predicted or predicted "
        "exactly; customers who bought were, on average, under-predicted."
    )


def render_coefficients(data):

    prediction = data.prediction
    terms, intercept = linear_terms(prediction.artifact, prediction.training)
    associations, correlation = feature_associations(prediction.training)
    official = data.rfm_hypotheses.set_index("Feature")["Spearman_Rho"]
    recency = terms.set_index("Feature").loc["Recency"]

    section_header(
        "Inside the Fitted Models",
        "Read from the saved artifact. These describe the models as fitted on "
        "the training cohort.",
    )

    left, right = st.columns([1.3, 1])

    with left, panel("Multiple Linear Regression Coefficients"):
        st.dataframe(
            terms,
            hide_index=True,
            column_config={
                "Coefficient": st.column_config.NumberColumn(
                    "£ per unit", format="%.4f"
                ),
                "TrainingSD": st.column_config.NumberColumn(
                    "Training SD", format="%,.2f"
                ),
                "PerSDChange": money_column("£ per 1 SD"),
            },
        )
        st.caption(
            f"Intercept {format_currency(intercept)}. The \"£ per 1 SD\" "
            "column multiplies each coefficient by the feature's training "
            "standard deviation so the three can be compared."
        )

    with right, panel("Random Forest Feature Importance"):
        importance = cached_importance(
            prediction.artifact, id(prediction.artifact)
        )
        fig = go.Figure(go.Bar(
            x=importance["Importance"],
            y=importance["Feature"],
            orientation="h",
            marker_color=MODEL_COLORS["Random Forest"],
            texttemplate="%{x:.1%}",
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}: %{x:.1%}<extra></extra>",
        ))
        fig.update_xaxes(tickformat=".0%", range=[0, 1.1])
        fig.update_yaxes(autorange="reversed")
        render_chart(fig, key="me_importance", height=220, show_legend=False)
        st.caption(
            "Impurity-based importance: how much each feature reduced error "
            "inside the trees. It is not a causal effect and tends to favour "
            "features with many distinct values."
        )

    with st.container(border=True):
        section_header(
            "The Positive Recency Coefficient", icon=":material/help:"
        )
        st.markdown(
            f"""
- **What the model says.** Holding frequency and monetary value fixed, the
  fitted model adds {format_currency(recency['Coefficient'])} to the estimate for
  each extra day since the last purchase.
- **What the hypothesis test says.** H1 found a *negative* rank association
  between recency and the 90-day outcome in the test cohort
  (ρ = {official['Recency']:.3f}). In the training cohort the dashboard computes
  ρ = {associations.set_index('Feature').loc['Recency', 'SpearmanWithOutcome']:.3f}.
- **These are different quantities.** The test looks at recency alone, uses
  ranks and measures a monotonic association. The coefficient is a linear,
  conditional association in pounds, given the other two features. They can
  differ in sign when features are correlated: in the training cohort recency
  has a Spearman correlation of
  {correlation.loc['Recency', 'Frequency']:.3f} with frequency and
  {correlation.loc['Recency', 'Monetary']:.3f} with monetary value.
- **What is not known.** The project contains no analysis that isolates why
  the conditional sign is positive. Correlated features show that a sign
  difference is *possible*, not that it is the explanation. The coefficient is
  a property of the fitted model, not evidence that waiting longer causes
  customers to spend more.
"""
        )
        st.caption(
            "Coefficients describe conditional associations in the training "
            "data, not causal effects."
        )

    st.dataframe(
        correlation.reset_index(names="Feature"),
        hide_index=True,
        column_config={
            column: st.column_config.NumberColumn(format="%.3f")
            for column in ["Recency", "Frequency", "Monetary"]
        },
    )
    st.caption(
        "Spearman correlations between the 180-day features in the training "
        "cohort, computed by the dashboard from prediction_train.csv."
    )


def render(data):

    render_design(data)
    render_performance(data)
    render_diagnostics(data)
    render_coefficients(data)

"""Sensitivity analyses, cancellation-review observations, the supplementary
cancellation sensitivity summary and limitations."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.layout import panel, section_header
from components.metrics import (
    format_count,
    format_currency,
    format_p_value,
    metric_row,
)
from components.model_charts import SHORT_NAMES
from components.tables import count_column, money_column
from components.theme import INDIGO, NEUTRAL
from services.cancellation_service import EXCEPTIONAL_LINE_VALUE
from services.evaluation_service import (
    cancellations_in_cohorts,
    flagged_by_segment,
    sensitivity_comparison,
)


def render_clustering(data):

    row = data.cluster_sensitivity.iloc[0]

    section_header(
        "Clustering Sensitivity: Without the Highest Spenders",
        "Official result (cluster_sensitivity.csv). The top 1% of customers by "
        "monetary value were removed, the log1p, scaler and K-Means steps "
        "refitted on the rest, and the new clusters compared with the "
        "original ones for the same customers.",
    )

    metric_row([
        dict(label="Customers Removed",
             value=format_count(row["Excluded_Customers"]),
             description="Highest-spending 1% (rounded up)."),
        dict(label="Customers Compared",
             value=format_count(row["Remaining_Customers"])),
        dict(label="Adjusted Rand Index",
             value=f"{row['Adjusted_Rand_Index']:.3f}",
             description="1 = identical grouping; 0 = no more agreement than "
                         "chance.",
             icon=":material/compare_arrows:"),
    ], per_row=3)

    st.markdown(
        f"""
- **Reading the result.** An ARI of {row['Adjusted_Rand_Index']:.3f} means the
  grouping stays largely, but not fully, the same. Because the scaler and
  K-Means were refitted on the remaining customers, boundaries could move for
  everyone, not only near the removed customers.
- **Comparison with stability.** The 80% random-subsample ARI for K = 4 was
  {data.cluster_stability.set_index('K').loc[4, 'Subsampling_ARI_Mean']:.3f}.
  Removing 1% of extreme spenders changed the solution more than removing 20%
  of customers at random, so extreme spenders have a noticeable influence.
- **The official segmentation is unchanged.** This was a check only.
"""
    )


def render_prediction(data):

    table = sensitivity_comparison(
        data.prediction.metrics, data.prediction_sensitivity
    )
    test_customers = len(data.prediction.test)
    trimmed = int(table["Customers"].iloc[0])

    section_header(
        "Prediction Sensitivity: Without the Largest Realised Outcomes",
        f"Official result (prediction_sensitivity.csv). The "
        f"{test_customers - trimmed:,} test customers with the largest actual "
        f"90-day values (top 1%) were left out and the stored predictions of "
        f"the other {trimmed:,} re-scored. No model was refitted.",
    )

    left, right = st.columns([1.2, 1])

    with left:
        st.dataframe(
            table,
            hide_index=True,
            column_order=[
                "Model", "MAE_All", "MAE_Trimmed", "RMSE_All", "RMSE_Trimmed",
                "R2_All", "R2_Trimmed",
            ],
            column_config={
                "MAE_All": money_column("MAE, all"),
                "MAE_Trimmed": money_column("MAE, without top 1%"),
                "RMSE_All": money_column("RMSE, all"),
                "RMSE_Trimmed": money_column("RMSE, without top 1%"),
                "R2_All": st.column_config.NumberColumn(
                    "R², all", format="%.3f"
                ),
                "R2_Trimmed": st.column_config.NumberColumn(
                    "R², without top 1%", format="%.3f"
                ),
            },
        )

    with right, panel("MAE With and Without the Top 1%"):
        fig = go.Figure()
        labels = [SHORT_NAMES[name] for name in table["Model"]]

        for column, name, color in [
            ("MAE_All", "All test customers", NEUTRAL),
            ("MAE_Trimmed", "Without top 1%", INDIGO),
        ]:
            fig.add_bar(
                x=labels, y=table[column], name=name, marker_color=color,
                hovertemplate=f"%{{x}}<br>{name}: £%{{y:,.2f}}<extra></extra>",
            )

        fig.update_layout(barmode="group",
                          legend=dict(orientation="h", y=1.15, x=0))
        fig.update_yaxes(tickprefix="£")
        render_chart(fig, key="me_sensitivity", height=280)

    linear = table.set_index("Model").loc["Multiple Linear Regression"]
    same_order = (
        list(table.sort_values("MAE_All")["Model"])
        == list(table.sort_values("MAE_Trimmed")["Model"])
    )

    st.markdown(
        f"""
- **Errors shrink, the ranking {'stays' if same_order else 'changes'}.**
  Linear regression's MAE falls from {format_currency(linear['MAE_All'])} to
  {format_currency(linear['MAE_Trimmed'])}; the order of the three models
  {'is the same' if same_order else 'is different'} on both sets.
- **R² falls** (from {linear['R2_All']:.3f} to {linear['R2_Trimmed']:.3f}).
  Removing the largest outcomes removes much of the variation that the models
  explained, so R² is not comparable between the two sets.
"""
    )

    st.warning(
        "**Limitation: customers were removed because of their realised "
        "outcome.** Who will spend the most is not known in advance, so this "
        "filter could not be applied when making real predictions. It removes "
        "the hardest cases by construction and shows how strongly a few large "
        "outcomes drive the error. It is not an estimate of performance on "
        "typical future customers.",
        icon=":material/warning:",
    )


def render_cancellation_observations(data):

    threshold = f"£{EXCEPTIONAL_LINE_VALUE:,.0f}"
    segments = flagged_by_segment(data.customers, data.pairs)
    cohorts = cancellations_in_cohorts(data.pairs, data.prediction.windows)
    large = data.pairs[data.pairs["Value"] >= EXCEPTIONAL_LINE_VALUE]

    with st.container(border=True):
        with st.container(horizontal=True):
            st.badge("Dashboard cancellation review", color="orange",
                     icon=":material/rule:")
            st.badge("Not part of the official analysis", color="gray")

        section_header(
            "Cancellation-Review Observations",
            "Inferred matches between purchase lines and later cancellation "
            "lines (see Data Quality Center). The official exports, segments "
            "and models were produced without this review and are unchanged.",
        )

        metric_row([
            dict(label=f"Likely Matches ≥ {threshold}",
                 value=format_count(len(large))),
            dict(label="Their Gross Value",
                 value=format_currency(large["Value"].sum())),
            dict(label="Customers Concerned",
                 value=format_count(large["CustomerID"].nunique())),
        ], per_row=3)

        left, right = st.columns(2)

        with left:
            st.markdown("**By official segment**")
            st.dataframe(
                segments,
                hide_index=True,
                column_config={
                    "LikelyCancelledValue": money_column(
                        "All likely-matched value"
                    ),
                    "LargeLines": count_column(f"Lines ≥ {threshold}"),
                    "LargeLineValue": money_column("Their value"),
                    "FlaggedCustomers": count_column("Customers flagged"),
                },
            )

        with right:
            st.markdown(f"**Lines ≥ {threshold} inside the prediction windows**")
            st.dataframe(
                cohorts,
                hide_index=True,
                column_config={
                    "Lines": count_column("Lines"),
                    "Customers": count_column("Customers"),
                    "Value": money_column("Value"),
                },
            )

        st.markdown(
            """
**Possible implications for the official results** (their size is estimated
in the supplementary analysis below):

- **RFM.** A likely-cancelled purchase still adds to Monetary and to Frequency,
  and can set Recency if it was the customer's latest purchase. Customer 16446,
  for example, has a recency of 1 day and £168,472.50 in gross value, of which
  £168,469.60 sits on one likely-cancelled line.
- **Segment value.** Segment monetary contributions include these lines, so the
  value of some segments, especially High-Value Loyal Customers, may be
  overstated by part of the amount shown.
- **Prediction training.** Lines in a feature window inflate the inputs; lines
  in an outcome window inflate the target the models learned from or were
  scored against.
"""
        )


def render_cancellation_robustness(data):
    """Concise summary of notebook 06, read from outputs/sensitivity."""

    with st.container(border=True):
        with st.container(horizontal=True):
            st.badge("Supplementary analysis · notebook 06", color="blue",
                     icon=":material/science:")
            st.badge("Not the official results", color="gray")

        section_header(
            "Supplementary Cancellation Sensitivity Analysis",
            "Read from outputs/sensitivity. RFM, the segmentation and the "
            "models were refitted in a separate experiment without "
            "likely-cancelled purchase lines. The official segments, models "
            "and exports were not changed and remain the primary results.",
        )

        if data.robustness is None:
            st.info(
                "The supplementary results could not be read: "
                f"{data.robustness_error}",
                icon=":material/info:",
            )
            return

        table = data.robustness.assign(
            Hypotheses=[
                ("H1–H3 supported" if rfm else "H1–H3 not all supported")
                + "; H4 " + ("supported" if h4 else "not supported")
                for rfm, h4 in zip(
                    data.robustness["RFMSupported"],
                    data.robustness["H4Supported"],
                )
            ],
        )
        st.dataframe(
            table,
            hide_index=True,
            column_order=[
                "Description", "ExcludedLines", "ExcludedValue",
                "AdjustedRandIndex", "LinearMAE", "BestModel", "Hypotheses",
            ],
            column_config={
                "Description": st.column_config.TextColumn("Scenario"),
                "ExcludedLines": count_column("Lines excluded"),
                "ExcludedValue": money_column("Their gross value"),
                "AdjustedRandIndex": st.column_config.NumberColumn(
                    "Segment agreement (ARI)", format="%.3f",
                    help="Agreement with the official segments for the "
                         "customers in both solutions (1 = identical).",
                ),
                "LinearMAE": st.column_config.NumberColumn(
                    "Linear MAE, adjusted target", format="£%,.2f",
                    help="Experimental linear model on the scenario's own "
                         "test cohort, scored against its adjusted target.",
                ),
                "BestModel": st.column_config.TextColumn(
                    "Best observed model"
                ),
                "Hypotheses": st.column_config.TextColumn("Hypothesis tests"),
            },
        )

        rows = data.robustness.set_index("Scenario")
        official = data.prediction.metrics.set_index("Model").loc[
            "Multiple Linear Regression", "MAE"
        ]
        same_ranking = bool(data.robustness["SameRanking"].all())

        st.markdown(
            f"""
- **Segments.** Agreement with the official segments stays high (ARI
  {rows.loc['A', 'AdjustedRandIndex']:.3f} in A,
  {rows.loc['B', 'AdjustedRandIndex']:.3f} in B). Of the
  {rows.loc['A', 'ChangedSegment']:,} and {rows.loc['B', 'ChangedSegment']:,}
  customers who change segment, {rows.loc['A', 'ChangedUnchangedRFM']:,} and
  {rows.loc['B', 'ChangedUnchangedRFM']:,} have unchanged RFM values: they move
  because the scaler and cluster centres were refitted.
- **Models.** {rows.loc['A', 'BestModel']} remains the best observed model in
  both scenarios, and the order of the three models is
  {'unchanged' if same_ranking else 'different'}.
- **Hypotheses.** H1–H3 remain
  {'supported' if rows['RFMSupported'].all() else 'not all supported'} and H4
  remains {'supported' if rows['H4Supported'].any() else 'not supported'}
  (p = {format_p_value(rows.loc['A', 'H4PValue'])} in A,
  {format_p_value(rows.loc['B', 'H4PValue'])} in B).
"""
        )

        st.warning(
            f"""
**How to read these results**

- **Inferred, not confirmed.** Excluded lines are *likely* cancellation
  matches. Some may be genuine purchases, and the adjusted values are not net
  revenue or profit.
- **Adjusted target definitions.** Each scenario's 90-day target also excludes
  its likely-cancelled lines, so its MAE is measured against a different
  target than the official {format_currency(official)}.
- **A lower MAE is not evidence of a better model.** The saved official
  linear model, unchanged, already scores
  {format_currency(rows.loc['A', 'SavedLinearMAEAdjustedTarget'])} (A) and
  {format_currency(rows.loc['B', 'SavedLinearMAEAdjustedTarget'])} (B) against
  the adjusted targets: much of the change comes from the target, not the
  model.
- **The original analytical results remain the official primary results.**
  This analysis only tests how robust their conclusions are.
""",
            icon=":material/warning:",
        )


def render_limitations(data):

    with st.container(border=True):
        section_header("Scientific Limitations", icon=":material/info:")
        st.markdown(
            """
- **Historical data.** All results describe one UK online retailer from
  December 2010 to December 2011; they do not describe current behaviour.
- **Identified customers only.** Rows without a CustomerID were removed, so
  results do not cover all sales.
- **Gross purchase value** is not net revenue or profit; returns are not
  subtracted.
- **Segmentation.** K = 4 was chosen for interpretability, not as the
  statistical optimum. Segment names summarise group tendencies.
- **Prediction.** One chronological split; the model ranking was chosen on the
  test cohort; customers overlap between cohorts; errors are heavy-tailed;
  customers without a purchase in the 180-day window receive no estimate.
- **Hypothesis tests** show associations in one cohort, not causal effects.
- **Marketing actions** are proposals; no campaign outcome has been measured.
"""
        )


def render(data):

    render_clustering(data)
    render_prediction(data)
    render_cancellation_observations(data)
    render_cancellation_robustness(data)
    render_limitations(data)

"""Hypothesis-testing tab: official results, reproduction and reading guide."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.layout import panel, section_header
from components.metrics import format_currency, format_p_value
from components.theme import AMBER, INDIGO, NEUTRAL
from services.evaluation_service import (
    HYPOTHESES,
    SIGNIFICANCE_LEVEL,
    decision_is_consistent,
    paired_bootstrap,
    reproduction_checks,
)


@st.cache_data(show_spinner="Repeating the paired bootstrap…")
def cached_bootstrap(test, iterations):

    return paired_bootstrap(test, iterations)


def results_table(rfm, model):
    """One row per hypothesis with the exported figures."""

    rows = []

    for row in rfm.itertuples():
        rows.append({
            "Hypothesis": row.Hypothesis,
            "Research hypothesis": HYPOTHESES[row.Hypothesis]["statement"],
            "Method": HYPOTHESES[row.Hypothesis]["method"] + ", Holm-adjusted",
            "Expected direction": HYPOTHESES[row.Hypothesis]["direction"],
            "Observed": f"ρ = {row.Spearman_Rho:.4f} (n = {row.Sample_Size:,})",
            "p-value": format_p_value(row.P_Value),
            "Adjusted p-value": format_p_value(row.Adjusted_P_Value),
            "α": f"{SIGNIFICANCE_LEVEL:.2f}",
            "Decision": row.Decision,
            "Conclusion": row.Conclusion,
        })

    h4 = model.iloc[0]
    rows.append({
        "Hypothesis": "H4",
        "Research hypothesis": HYPOTHESES["H4"]["statement"],
        "Method": HYPOTHESES["H4"]["method"]
        + f", {h4['Bootstrap_Iterations']:,.0f} resamples",
        "Expected direction": HYPOTHESES["H4"]["direction"],
        "Observed": (
            f"{format_currency(h4['Mean_Error_Difference'])} "
            f"[95% CI {format_currency(h4['CI_Lower_95'])} to "
            f"{format_currency(h4['CI_Upper_95'])}]"
        ),
        "p-value": format_p_value(h4["P_Value"]),
        "Adjusted p-value": "Not applicable",
        "α": f"{SIGNIFICANCE_LEVEL:.2f}",
        "Decision": h4["Decision"],
        "Conclusion": h4["Conclusion"],
    })

    return pd.DataFrame(rows)


def interpretation(row):
    """Plain-English reading of one RFM hypothesis result."""

    feature = row.Feature.lower()
    direction = "lower" if row.Expected_Direction == "less" else "higher"
    supported = row.Decision == "Reject H0"

    if not supported:
        return (
            f"The test cohort does not provide sufficient evidence that "
            f"customers with {direction} 180-day {feature} spend more in the "
            "next 90 days."
        )

    return (
        f"In the test cohort, customers with {direction} 180-day {feature} "
        f"tended to spend more in the next 90 days (ρ = "
        f"{row.Spearman_Rho:.3f}). The association is clearly distinguishable "
        f"from zero after the Holm adjustment (adjusted p = "
        f"{format_p_value(row.Adjusted_P_Value)}). It is an association "
        "between ranks, not proof that changing the feature would change "
        "spending."
    )


def render_cards(data):

    h4 = data.model_hypothesis.iloc[0]

    def card(hypothesis, observed, p_text, decision, text):
        definition = HYPOTHESES[hypothesis]
        color = "green" if decision == "Reject H0" else "orange"

        with st.container(border=True, height="stretch"):
            with st.container(horizontal=True):
                st.badge(hypothesis, color="primary")
                st.badge(decision, color=color)
            st.markdown(f"**{definition['statement']}**")
            st.caption(f"H0: {definition['null']}")
            st.markdown(
                f"{definition['method']} · expected "
                f"{definition['direction'].lower()}  \n"
                f"**Observed:** {observed}  \n**{p_text}**"
            )
            st.markdown(text)

    columns = st.columns(2)

    for position, row in enumerate(data.rfm_hypotheses.itertuples()):
        with columns[position % 2]:
            card(
                row.Hypothesis,
                f"Spearman ρ = {row.Spearman_Rho:.4f}, n = {row.Sample_Size:,}",
                f"p = {format_p_value(row.P_Value)}; Holm-adjusted p = "
                f"{format_p_value(row.Adjusted_P_Value)}; "
                f"α = {SIGNIFICANCE_LEVEL}",
                row.Decision,
                interpretation(row),
            )

    with columns[1]:
        card(
            "H4",
            f"Linear MAE {format_currency(h4['Linear_MAE'])}, Random Forest "
            f"MAE {format_currency(h4['Random_Forest_MAE'])}; mean difference "
            f"{format_currency(h4['Mean_Error_Difference'])} (95% bootstrap "
            f"interval {format_currency(h4['CI_Lower_95'])} to "
            f"{format_currency(h4['CI_Upper_95'])})",
            f"p = {format_p_value(h4['P_Value'])}; α = {SIGNIFICANCE_LEVEL}",
            h4["Decision"],
            "**The proposed Random Forest superiority was not supported.** "
            "Random Forest had the *higher* average error, so the difference "
            "is negative, the opposite of the hypothesised direction. The "
            "whole 95% interval lies below zero; as a description, this is "
            "consistent with Linear Regression having the lower error on this "
            "test cohort. That reverse comparison was not the pre-specified "
            "hypothesis and was not tested formally.",
        )


def render_bootstrap(data):

    h4 = data.model_hypothesis.iloc[0]
    result = cached_bootstrap(
        data.prediction.test, int(h4["Bootstrap_Iterations"])
    )

    with panel(
        "Bootstrap Distribution of the Mean Error Difference",
        "Linear absolute error − Random Forest absolute error, per customer; "
        "positive values would favour Random Forest. Recomputed with the "
        "notebook's seed (42).",
        icon=":material/ssid_chart:",
    ):
        fig = go.Figure(go.Histogram(
            x=result["means"], nbinsx=60, marker_color=INDIGO,
            name="Bootstrap means",
            hovertemplate="£%{x:,.2f}<br>Resamples: %{y}<extra></extra>",
        ))

        for x, text, color, dash in [
            (0, "No difference", NEUTRAL, "dash"),
            (result["observed"], "Observed", AMBER, "solid"),
            (result["lower"], "2.5%", AMBER, "dot"),
            (result["upper"], "97.5%", AMBER, "dot"),
        ]:
            fig.add_vline(
                x=x, line_color=color, line_dash=dash,
                annotation_text=text, annotation_position="top",
            )

        fig.update_xaxes(title="Mean difference in absolute error (£)",
                         tickprefix="£")
        fig.update_yaxes(title="Bootstrap resamples")
        render_chart(fig, key="me_bootstrap", height=340, show_legend=False)

    return result


def render_reproduction(data, bootstrap):

    checks = reproduction_checks(
        data.rfm_hypotheses, data.model_hypothesis, data.prediction.test,
        bootstrap,
    )
    decisions = [
        decision_is_consistent(row.Adjusted_P_Value, row.Decision)
        for row in data.rfm_hypotheses.itertuples()
    ] + [
        decision_is_consistent(
            data.model_hypothesis.iloc[0]["P_Value"],
            data.model_hypothesis.iloc[0]["Decision"],
        )
    ]

    with st.expander(
        f"Reproduction check: {int(checks['Matches'].sum())} of "
        f"{len(checks)} published figures recomputed exactly",
        icon=":material/verified:",
    ):
        st.caption(
            "Recomputed from test_predictions.csv with the notebook's method "
            "(SciPy one-sided Spearman, Holm step-down, NumPy bootstrap with "
            "seed 42). The official results remain the exported tables."
        )
        st.dataframe(
            checks,
            hide_index=True,
            column_config={
                "Exported": st.column_config.NumberColumn(format="%.6g"),
                "Recomputed": st.column_config.NumberColumn(format="%.6g"),
                "Matches": st.column_config.CheckboxColumn("Matches"),
            },
        )
        st.caption(
            "Every exported decision follows from its p-value and α = "
            f"{SIGNIFICANCE_LEVEL}: {'yes' if all(decisions) else 'no'}."
        )


def render(data):

    section_header(
        "Statistical Hypothesis Tests",
        f"Official results (rfm_hypothesis_results.csv and "
        f"model_hypothesis_results.csv). All tests used the "
        f"{data.rfm_hypotheses['Sample_Size'].iloc[0]:,} customers of the "
        f"testing cohort and a significance level of α = "
        f"{SIGNIFICANCE_LEVEL}.",
    )

    st.dataframe(
        results_table(data.rfm_hypotheses, data.model_hypothesis),
        hide_index=True,
        column_config={
            "Research hypothesis": st.column_config.TextColumn(width="large"),
            "Method": st.column_config.TextColumn(width="medium"),
        },
    )

    st.caption(
        "H1–H3 are one-sided tests of three related features against the same "
        "outcome, so their p-values were adjusted with the Holm method to keep "
        "the chance of any false rejection at or below α. H4 is a single test "
        "and needs no adjustment."
    )

    render_cards(data)
    bootstrap = render_bootstrap(data)
    render_reproduction(data, bootstrap)

    with st.container(border=True):
        section_header("Reading These Results Correctly",
                       icon=":material/school:")
        st.markdown(
            """
- **A p-value is not the probability that a hypothesis is true.** It is the
  probability of a result at least this extreme *if* the null hypothesis were
  true.
- **"Fail to reject H0" is not proof of H0.** It means the data did not provide
  enough evidence for the stated alternative.
- **Association is not causation.** H1–H3 describe how historical behaviour
  ranks against later spending. They do not show that changing recency,
  frequency or monetary value would change spending.
- **Very small p-values reflect the sample size as well as the effect.** Read
  them together with ρ, which shows the strength of the association.
- **One cohort, one period.** The tests use the 2011 testing cohort only.
"""
        )

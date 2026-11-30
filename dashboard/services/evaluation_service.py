"""Calculations behind the Model Evaluation page.

The official results are the exported tables of notebooks 04 and 05. Functions
here either describe those exports or recompute a published figure from the
exported data **only to check that it reproduces**. No model is refitted or
retrained, and the saved artifacts are only read.
"""

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from services.cancellation_service import EXCEPTIONAL_LINE_VALUE
from services.customer_service import RFM, SEGMENTS, review_candidates
from services.prediction_service import FEATURES, MODEL_COLUMNS, TARGET


# Settings of the official tests in notebook 05.

SIGNIFICANCE_LEVEL = 0.05
BOOTSTRAP_SEED = 42
FINAL_K = 4

# Research hypotheses as defined by the tests in notebook 05. The wording is a
# plain-English statement of each test's alternative hypothesis.

HYPOTHESES = {
    "H1": {
        "statement": "Customers who purchased more recently (lower 180-day "
                     "recency) go on to spend more in the following 90 days.",
        "null": "No negative monotonic association between recency and "
                "future purchase value.",
        "method": "One-sided Spearman rank correlation",
        "direction": "Negative (alternative: less than 0)",
    },
    "H2": {
        "statement": "Customers with more purchase invoices in the previous "
                     "180 days go on to spend more in the following 90 days.",
        "null": "No positive monotonic association between frequency and "
                "future purchase value.",
        "method": "One-sided Spearman rank correlation",
        "direction": "Positive (alternative: greater than 0)",
    },
    "H3": {
        "statement": "Customers with higher gross purchase value in the "
                     "previous 180 days go on to spend more in the following "
                     "90 days.",
        "null": "No positive monotonic association between monetary value "
                "and future purchase value.",
        "method": "One-sided Spearman rank correlation",
        "direction": "Positive (alternative: greater than 0)",
    },
    "H4": {
        "statement": "Random Forest predicts future purchase value with a "
                     "lower mean absolute error than Multiple Linear "
                     "Regression.",
        "null": "Random Forest's mean absolute error is not lower than "
                "Multiple Linear Regression's.",
        "method": "Paired customer-level bootstrap of absolute errors "
                  "(one-sided)",
        "direction": "Positive difference (Linear error − Random Forest "
                     "error > 0)",
    },
}

DIRECTIONS = {"less": "less", "greater": "greater"}


# Hypothesis tests: reproduction checks


def spearman_tests(test, definitions):
    """One-sided Spearman tests of each feature against the 90-day outcome.

    definitions: rows with Feature and Expected_Direction ("less"/"greater").
    """

    rows = []

    for row in definitions.itertuples():
        result = spearmanr(
            test[row.Feature], test[TARGET],
            alternative=DIRECTIONS[row.Expected_Direction],
        )
        rows.append({
            "Hypothesis": row.Hypothesis,
            "Feature": row.Feature,
            "Spearman_Rho": float(result.statistic),
            "P_Value": float(result.pvalue),
        })

    table = pd.DataFrame(rows)
    table["Adjusted_P_Value"] = holm(table["P_Value"].to_numpy())

    return table


def holm(p_values):
    """Holm step-down adjusted p-values, in the original order."""

    p_values = np.asarray(p_values, dtype=float)
    count = len(p_values)
    order = np.argsort(p_values)
    adjusted = np.empty(count)
    running = 0.0

    for rank, position in enumerate(order):
        running = max(running, (count - rank) * p_values[position])
        adjusted[position] = min(running, 1.0)

    return adjusted


def absolute_errors(test, model):

    return (test[TARGET] - test[MODEL_COLUMNS[model]]).abs()


def paired_bootstrap(test, iterations, seed=BOOTSTRAP_SEED):
    """Repeat notebook 05's paired bootstrap of Linear − Random Forest error.

    Returns the observed mean difference, the 2.5th and 97.5th percentiles of
    the bootstrap means, the one-sided p-value for "difference > 0" and the
    bootstrap means themselves.
    """

    difference = (
        absolute_errors(test, "Multiple Linear Regression")
        - absolute_errors(test, "Random Forest")
    ).to_numpy()
    observed = difference.mean()

    rng = np.random.default_rng(seed)
    means = np.empty(iterations)

    for i in range(iterations):
        means[i] = rng.choice(
            difference, size=len(difference), replace=True
        ).mean()

    lower, upper = np.percentile(means, [2.5, 97.5])
    p_value = (1 + np.sum(means - observed >= observed)) / (iterations + 1)

    return {
        "observed": float(observed),
        "lower": float(lower),
        "upper": float(upper),
        "p_value": float(p_value),
        "means": means,
    }


def reproduction_checks(rfm_results, model_results, test, bootstrap):
    """Compare each published test figure with a recomputation."""

    recomputed = spearman_tests(test, rfm_results).set_index("Hypothesis")
    official = rfm_results.set_index("Hypothesis")
    h4 = model_results.iloc[0]
    rows = []

    for hypothesis in official.index:
        for column, label in [
            ("Spearman_Rho", "Spearman ρ"),
            ("P_Value", "p-value"),
            ("Adjusted_P_Value", "Holm-adjusted p-value"),
        ]:
            rows.append((
                hypothesis, label,
                official.loc[hypothesis, column],
                recomputed.loc[hypothesis, column],
            ))

    for key, label, column in [
        ("observed", "Mean error difference (£)", "Mean_Error_Difference"),
        ("lower", "95% interval, lower (£)", "CI_Lower_95"),
        ("upper", "95% interval, upper (£)", "CI_Upper_95"),
        ("p_value", "Bootstrap p-value", "P_Value"),
    ]:
        rows.append(("H4", label, float(h4[column]), bootstrap[key]))

    table = pd.DataFrame(
        rows, columns=["Hypothesis", "Figure", "Exported", "Recomputed"]
    )
    table["Matches"] = np.isclose(
        table["Exported"], table["Recomputed"], rtol=1e-9, atol=1e-12
    )

    return table


def decision_is_consistent(p_value, decision, alpha=SIGNIFICANCE_LEVEL):
    """True when the exported decision follows from p and alpha."""

    return (p_value < alpha) == (decision == "Reject H0")


# Prediction diagnostics


def model_overview(metrics):
    """Exported metrics plus two derived columns.

    MAEReductionPct: improvement of MAE over the Median Baseline.
    RMSEtoMAE: how much larger RMSE is than MAE; large ratios mean a few very
    large errors dominate RMSE.
    """

    table = metrics.set_index("Model").loc[list(MODEL_COLUMNS)].reset_index()
    baseline = table.loc[table["Model"] == "Median Baseline", "MAE"].iloc[0]

    table["MAEReductionPct"] = (1 - table["MAE"] / baseline) * 100
    table["RMSEtoMAE"] = table["RMSE"] / table["MAE"]

    return table


def errors_by_outcome(test):
    """Errors for customers who did and did not buy in the outcome window.

    Error is predicted − actual, so a negative mean means under-prediction.
    """

    groups = {
        "No purchase in outcome window": test[TARGET] == 0,
        "Purchased in outcome window": test[TARGET] > 0,
    }
    rows = []

    for model, column in MODEL_COLUMNS.items():
        for group, mask in groups.items():
            error = test.loc[mask, column] - test.loc[mask, TARGET]
            rows.append({
                "Model": model,
                "Group": group,
                "Customers": int(mask.sum()),
                "MAE": float(error.abs().mean()),
                "MeanError": float(error.mean()),
                "PredictedZeroPct": float(
                    (test.loc[mask, column] == 0).mean() * 100
                ),
            })

    return pd.DataFrame(rows)


def linear_terms(artifact, training):
    """Coefficients of the saved linear model, with a per-SD illustration.

    PerSDChange: the coefficient times the feature's standard deviation in the
    training cohort, so that the three features can be compared on a common
    scale. Both describe the fitted model, not causal effects.
    """

    model = artifact.models["Multiple Linear Regression"]
    names = list(model.feature_names_in_)
    sd = training[names].std()

    table = pd.DataFrame({
        "Feature": names,
        "Coefficient": model.coef_,
        "TrainingSD": sd.to_numpy(),
    })
    table["PerSDChange"] = table["Coefficient"] * table["TrainingSD"]

    return table, float(model.intercept_)


def forest_importance(artifact):
    """Impurity-based importances of the saved Random Forest."""

    model = artifact.models["Random Forest"]

    return pd.DataFrame({
        "Feature": list(model.feature_names_in_),
        "Importance": model.feature_importances_,
    }).sort_values("Importance", ascending=False, ignore_index=True)


def feature_associations(training):
    """Spearman correlations in the training cohort.

    Returns (each feature with the outcome, the predictor correlation matrix).
    Descriptive only; computed by the dashboard from prediction_train.csv.
    """

    with_target = pd.DataFrame({
        "Feature": FEATURES,
        "SpearmanWithOutcome": [
            float(spearmanr(training[f], training[TARGET]).statistic)
            for f in FEATURES
        ],
    })

    return with_target, training[FEATURES].corr(method="spearman")


def sensitivity_comparison(metrics, sensitivity):
    """Official test metrics beside those without the top 1% of outcomes."""

    table = metrics.merge(
        sensitivity, on="Model", suffixes=("_All", "_Trimmed")
    )
    table = table.set_index("Model").loc[list(MODEL_COLUMNS)].reset_index()

    for metric in ["MAE", "RMSE", "R2"]:
        table[f"{metric}_Change"] = (
            table[f"{metric}_Trimmed"] - table[f"{metric}_All"]
        )

    return table


# Clustering


def skewness(customers):
    """Skewness of full-period RFM before and after log1p (computed here)."""

    values = customers[RFM]

    return pd.DataFrame({
        "Feature": RFM,
        "Original": values.skew().to_numpy(),
        "AfterLog1p": np.log1p(values).skew().to_numpy(),
    })


def scaler_parameters(artifact):
    """Mean and standard deviation the saved scaler uses, in log1p units."""

    scaler = artifact["scaler"]

    return pd.DataFrame({
        "Feature": list(artifact["features"]),
        "MeanLog1p": scaler.mean_,
        "SDLog1p": scaler.scale_,
    })


def _scaled(artifact, customers):

    features = list(artifact["features"])

    return artifact["scaler"].transform(np.log1p(customers[features]))


def assignment_agreement(artifact, customers):
    """Share of customers whose saved cluster the saved model reproduces."""

    predicted = artifact["model"].predict(_scaled(artifact, customers))

    return float((predicted == customers["Cluster"].to_numpy()).mean())


def cluster_centres(artifact):
    """K-Means centres converted back to days, invoices and pounds.

    Centres live in standardised log space; undoing the scaler and log1p gives
    a typical profile per cluster (close to a geometric mean, not a median).
    """

    model = artifact["model"]
    original = np.expm1(
        artifact["scaler"].inverse_transform(model.cluster_centers_)
    )
    names = artifact["segment_names"]

    table = pd.DataFrame(original, columns=list(artifact["features"]))
    table.insert(0, "Segment", [names[i] for i in range(len(table))])
    order = {name: position for position, name in enumerate(SEGMENTS)}

    return table.sort_values(
        "Segment", key=lambda s: s.map(order), ignore_index=True
    )


def candidate_sizes(profiles):
    """Cluster sizes per candidate K, largest first, with a size rank."""

    table = profiles.sort_values(
        ["K", "Customers"], ascending=[True, False]
    ).copy()
    table["SizeRank"] = table.groupby("K").cumcount() + 1

    return table.reset_index(drop=True)


# Cancellation-review observations (separate from the official analysis)


def flagged_by_segment(customers, pairs, threshold=EXCEPTIONAL_LINE_VALUE):
    """Per segment: likely-cancelled value and customers with large lines."""

    segment_of = customers.set_index("CustomerID")["Segment"]
    likely = pairs.assign(Segment=pairs["CustomerID"].map(segment_of))
    large = likely[likely["Value"] >= threshold]
    flagged = review_candidates(customers, pairs, threshold)

    table = pd.DataFrame({"Segment": SEGMENTS})
    table["LikelyCancelledValue"] = table["Segment"].map(
        likely.groupby("Segment")["Value"].sum()
    ).fillna(0.0)
    table["LargeLines"] = table["Segment"].map(
        large.groupby("Segment").size()
    ).fillna(0).astype(int)
    table["LargeLineValue"] = table["Segment"].map(
        large.groupby("Segment")["Value"].sum()
    ).fillna(0.0)
    table["FlaggedCustomers"] = table["Segment"].map(
        flagged.groupby("Segment").size()
    ).fillna(0).astype(int)

    return table


def cancellations_in_cohorts(pairs, windows, threshold=EXCEPTIONAL_LINE_VALUE):
    """Large likely-cancelled purchase lines inside each prediction window.

    Purchases dated in [HistoryStart, Cutoff) feed the features; purchases in
    [Cutoff, TargetEnd) feed the 90-day outcome.
    """

    large = pairs[pairs["Value"] >= threshold]
    rows = []

    for window in windows.itertuples():
        for part, start, end in [
            ("Feature window (180 days)", window.HistoryStart, window.Cutoff),
            ("Outcome window (90 days)", window.Cutoff, window.TargetEnd),
        ]:
            inside = large[
                (large["PurchaseDate"] >= start) & (large["PurchaseDate"] < end)
            ]
            rows.append({
                "Cohort": window.Cohort,
                "Window": part,
                "Lines": len(inside),
                "Customers": int(inside["CustomerID"].nunique()),
                "Value": float(inside["Value"].sum()),
            })

    return pd.DataFrame(rows)


# Supplementary cancellation sensitivity analysis (notebook 06)
#
# The notebook refitted the segmentation and the models in a separate
# experiment after excluding likely-cancelled purchase lines. Its exports are
# described here; they never replace the official results.

ROBUSTNESS_SCENARIOS = ("A", "B")
OWN_COHORT = "Own eligible test cohort, own target"
RFM_HYPOTHESES = ("H1", "H2", "H3")


def _scenario_row(frame, scenario, filename):

    rows = frame[frame["Scenario"] == scenario]

    if len(rows) != 1:
        raise ValueError(
            f"{filename} must contain exactly one row for scenario {scenario}."
        )

    return rows.iloc[0]


def _model_order(models, scenario):
    """Models of one scenario from lowest to highest own-cohort MAE."""

    own = models[
        (models["Evaluation"] == OWN_COHORT) & (models["Scenario"] == scenario)
    ].set_index("Model")["MAE"]

    if sorted(own.index) != sorted(MODEL_COLUMNS):
        raise ValueError(
            "predictive_model_comparison.csv must contain the three models "
            f"for scenario {scenario}."
        )

    return own.sort_values()


def cancellation_robustness(scenarios, segmentation, models, hypotheses):
    """One row per supplementary scenario, read from the notebook 06 exports.

    LinearMAE is each scenario's experimental linear model on its own test
    cohort and adjusted target. SavedLinearMAEAdjustedTarget is the saved
    official linear model, unchanged, scored on the same scenario's common test
    customers against the adjusted target: the part of the MAE change that
    comes from the target definition alone.
    """

    original_order = list(_model_order(models, "Original").index)
    rows = []

    for scenario in ROBUSTNESS_SCENARIOS:
        summary = _scenario_row(scenarios, scenario, "scenario_summary.csv")
        agreement = _scenario_row(
            segmentation, scenario, "segmentation_comparison.csv"
        )
        order = _model_order(models, scenario)
        saved = models[
            (models["Scenario"] == scenario)
            & (models["Evaluation"] != OWN_COHORT)
            & (models["Models"] == "Original (saved)")
            & (models["Features"] == "Original")
            & (models["Target"] == "Adjusted")
        ]
        saved_linear = _scenario_row(
            saved[saved["Model"] == "Multiple Linear Regression"], scenario,
            "predictive_model_comparison.csv (saved models, adjusted target)",
        )
        tests = hypotheses[hypotheses["Scenario"] == scenario]
        tests = tests.set_index("Hypothesis")

        if sorted(tests.index) != sorted(RFM_HYPOTHESES + ("H4",)):
            raise ValueError(
                "hypothesis_comparison.csv must contain H1–H4 for scenario "
                f"{scenario}."
            )

        rfm = tests.loc[list(RFM_HYPOTHESES)]

        rows.append({
            "Scenario": scenario,
            "Description": summary["Description"],
            "ExcludedLines": int(summary["ExcludedLines"]),
            "ExcludedValue": float(summary["ExcludedGrossValueGBP"]),
            "ExcludedSharePct": float(summary["ExcludedShareOfGrossPct"]),
            "CustomersAffected": int(summary["CustomersAffected"]),
            "AdjustedRandIndex": float(agreement["AdjustedRandIndex"]),
            "SameSegmentPct": float(agreement["SameSegmentPct"]),
            "ChangedSegment": int(agreement["ChangedSegmentCustomers"]),
            "ChangedUnchangedRFM": int(
                agreement["ChangedSegmentWithUnchangedRFM"]
            ),
            "LinearMAE": float(order["Multiple Linear Regression"]),
            "SavedLinearMAEAdjustedTarget": float(saved_linear["MAE"]),
            "BestModel": order.index[0],
            "SameRanking": list(order.index) == original_order,
            "RFMSupported": bool((rfm["Decision"] == "Reject H0").all()),
            "H4Supported": tests.loc["H4", "Decision"] == "Reject H0",
            "H4PValue": float(tests.loc["H4", "P_Value"]),
        })

    return pd.DataFrame(rows)


def conclusions_hold(robustness, original_best):
    """True when every scenario keeps the official conclusions: the same best
    observed model, H1–H3 supported and H4 not supported."""

    return bool(
        (robustness["BestModel"] == original_best).all()
        and robustness["RFMSupported"].all()
        and not robustness["H4Supported"].any()
    )

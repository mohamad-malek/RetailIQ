"""Model evaluation calculations against the official exports."""

import csv
import unittest

import numpy as np
from statsmodels.stats.multitest import multipletests

from services.data_service import (
    load_customers,
    load_model_results,
    load_predictions,
    load_reviewed_transactions,
    load_segmentation_artifact,
    load_segments,
    load_table,
    load_training_data,
)
from services.evaluation_service import (
    HYPOTHESES,
    SIGNIFICANCE_LEVEL,
    assignment_agreement,
    cancellations_in_cohorts,
    candidate_sizes,
    cluster_centres,
    decision_is_consistent,
    errors_by_outcome,
    feature_associations,
    flagged_by_segment,
    forest_importance,
    holm,
    linear_terms,
    model_overview,
    paired_bootstrap,
    reproduction_checks,
    sensitivity_comparison,
    skewness,
    spearman_tests,
)
from services.prediction_service import evaluation_windows, load_artifact
from tests.helpers import TABLES_PATH
from views.predictive_intelligence import large_cancelled_lines


def table_rows(filename):

    with open(TABLES_PATH / filename, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


class Hypotheses(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.test = load_predictions()
        cls.rfm = load_table("rfm_hypothesis_results.csv")
        cls.model = load_table("model_hypothesis_results.csv")
        cls.bootstrap = paired_bootstrap(
            cls.test, int(cls.model["Bootstrap_Iterations"].iloc[0])
        )

    def test_holm_agrees_with_statsmodels(self):
        rng = np.random.default_rng(0)

        for _ in range(20):
            p = rng.uniform(0, 0.2, size=rng.integers(2, 8))
            expected = multipletests(p, alpha=0.05, method="holm")[1]
            np.testing.assert_allclose(holm(p), expected)

    def test_spearman_and_holm_reproduce_the_export(self):
        recomputed = spearman_tests(self.test, self.rfm)

        for column in ["Spearman_Rho", "P_Value", "Adjusted_P_Value"]:
            np.testing.assert_allclose(
                recomputed[column], self.rfm[column], rtol=1e-9
            )

    def test_bootstrap_reproduces_the_exported_interval(self):
        official = {k: float(v) for k, v in table_rows(
            "model_hypothesis_results.csv"
        )[0].items() if k not in {"Hypothesis", "Decision", "Conclusion"}}

        self.assertAlmostEqual(
            self.bootstrap["observed"], official["Mean_Error_Difference"], 9
        )
        self.assertAlmostEqual(self.bootstrap["lower"], official["CI_Lower_95"], 9)
        self.assertAlmostEqual(self.bootstrap["upper"], official["CI_Upper_95"], 9)
        self.assertAlmostEqual(self.bootstrap["p_value"], official["P_Value"], 12)
        self.assertEqual(len(self.bootstrap["means"]), 10_000)
        # The whole interval lies below zero.
        self.assertLess(self.bootstrap["upper"], 0)

    def test_reproduction_table_reports_every_figure(self):
        checks = reproduction_checks(
            self.rfm, self.model, self.test, self.bootstrap
        )
        self.assertEqual(len(checks), 13)
        self.assertTrue(checks["Matches"].all())

        broken = self.rfm.copy()
        broken.loc[0, "Spearman_Rho"] += 0.01
        checks = reproduction_checks(
            broken, self.model, self.test, self.bootstrap
        )
        self.assertEqual(int((~checks["Matches"]).sum()), 1)

    def test_decisions(self):
        for row in self.rfm.itertuples():
            with self.subTest(row.Hypothesis):
                self.assertEqual(row.Decision, "Reject H0")
                self.assertTrue(
                    decision_is_consistent(row.Adjusted_P_Value, row.Decision)
                )

        h4 = self.model.iloc[0]
        self.assertEqual(h4["Decision"], "Fail to reject H0")
        self.assertEqual(h4["Conclusion"], "Hypothesis not supported")
        self.assertGreater(h4["P_Value"], SIGNIFICANCE_LEVEL)
        self.assertTrue(decision_is_consistent(h4["P_Value"], h4["Decision"]))
        self.assertFalse(decision_is_consistent(0.01, "Fail to reject H0"))
        self.assertEqual(set(HYPOTHESES), {"H1", "H2", "H3", "H4"})

    def test_h4_mae_values_match_the_model_comparison(self):
        metrics = load_model_results().set_index("Model")["MAE"]
        h4 = self.model.iloc[0]
        self.assertAlmostEqual(
            h4["Linear_MAE"], metrics["Multiple Linear Regression"], 9
        )
        self.assertAlmostEqual(
            h4["Random_Forest_MAE"], metrics["Random Forest"], 9
        )


class PredictionDiagnostics(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.test = load_predictions()
        cls.training = load_training_data()
        cls.metrics = load_model_results()
        cls.artifact = load_artifact()

    def test_model_overview(self):
        table = model_overview(self.metrics).set_index("Model")
        baseline = table.loc["Median Baseline", "MAE"]

        self.assertAlmostEqual(
            table.loc["Multiple Linear Regression", "MAEReductionPct"],
            (1 - 623.4075196116339 / baseline) * 100,
        )
        self.assertAlmostEqual(table.loc["Median Baseline", "MAEReductionPct"], 0)
        self.assertAlmostEqual(
            table.loc["Random Forest", "RMSEtoMAE"],
            3229.2939659812077 / 667.2235507720776,
        )

    def test_errors_by_outcome_add_up_to_the_official_mae(self):
        table = errors_by_outcome(self.test)
        official = self.metrics.set_index("Model")["MAE"]

        for model, part in table.groupby("Model"):
            with self.subTest(model):
                self.assertEqual(part["Customers"].sum(), 2783)
                weighted = (part["MAE"] * part["Customers"]).sum() / 2783
                self.assertAlmostEqual(weighted, official[model], 6)

        none = table[table["Group"].str.startswith("No purchase")]
        self.assertEqual(set(none["Customers"]), {1064})
        # Predictions are never negative, so nobody without a purchase is
        # under-predicted.
        self.assertTrue((none["MeanError"] >= 0).all())
        baseline = table[table["Model"] == "Median Baseline"]
        self.assertEqual(set(baseline["PredictedZeroPct"]), {100.0})

    def test_linear_terms_are_read_from_the_saved_model(self):
        terms, intercept = linear_terms(self.artifact, self.training)
        terms = terms.set_index("Feature")

        self.assertAlmostEqual(terms.loc["Recency", "Coefficient"], 0.5662, 4)
        self.assertGreater(terms.loc["Recency", "Coefficient"], 0)
        self.assertAlmostEqual(intercept, -241.5993, 4)
        self.assertAlmostEqual(
            terms.loc["Monetary", "PerSDChange"],
            terms.loc["Monetary", "Coefficient"]
            * self.training["Monetary"].std(),
        )

    def test_recency_association_is_negative_in_both_cohorts(self):
        associations, correlation = feature_associations(self.training)
        recency = associations.set_index("Feature").loc[
            "Recency", "SpearmanWithOutcome"
        ]
        self.assertLess(recency, 0)
        self.assertLess(correlation.loc["Recency", "Frequency"], 0)
        np.testing.assert_allclose(np.diag(correlation), 1.0)

    def test_forest_importance(self):
        importance = forest_importance(self.artifact)
        self.assertAlmostEqual(importance["Importance"].sum(), 1.0)
        self.assertEqual(importance["Feature"].iloc[0], "Monetary")

    def test_sensitivity_comparison(self):
        table = sensitivity_comparison(
            self.metrics, load_table("prediction_sensitivity.csv")
        ).set_index("Model")

        self.assertEqual(set(table["Customers"]), {2755})
        self.assertAlmostEqual(
            table.loc["Multiple Linear Regression", "MAE_Trimmed"],
            457.22851889753656,
        )
        self.assertTrue((table["MAE_Change"] < 0).all())
        self.assertEqual(
            list(table.sort_values("MAE_All").index),
            list(table.sort_values("MAE_Trimmed").index),
        )


class Clustering(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.artifact = load_segmentation_artifact()
        cls.customers = load_customers()

    def test_saved_model_reproduces_every_assignment(self):
        self.assertEqual(assignment_agreement(self.artifact, self.customers), 1.0)

    def test_centres_are_in_original_units_and_named(self):
        centres = cluster_centres(self.artifact).set_index("Segment")
        self.assertEqual(set(centres.index), set(load_segments()["Segment"]))
        self.assertLess(
            centres.loc["High-Value Loyal Customers", "Recency"],
            centres.loc["Inactive Low-Value Customers", "Recency"],
        )
        self.assertGreater(
            centres.loc["High-Value Loyal Customers", "Monetary"],
            centres.loc["Recent Low-Value Customers", "Monetary"],
        )

    def test_log_transform_reduces_skewness(self):
        table = skewness(self.customers).set_index("Feature")
        self.assertTrue(
            (table["AfterLog1p"].abs() < table["Original"].abs()).all()
        )

    def test_candidate_sizes_cover_every_customer(self):
        sizes = candidate_sizes(load_table("candidate_cluster_profiles.csv"))
        totals = sizes.groupby("K")["Customers"].sum()
        self.assertEqual(set(totals), {4334})
        self.assertEqual(list(totals.index), [2, 3, 4, 5])
        smallest = sizes.groupby("K")["Customers"].min()
        evaluation = load_table("cluster_evaluation.csv").set_index("K")
        for k in totals.index:
            self.assertEqual(smallest[k], evaluation.loc[k, "Smallest_Cluster"])

    def test_two_clusters_score_better_than_four(self):
        evaluation = load_table("cluster_evaluation.csv").set_index("K")
        self.assertEqual(evaluation["Silhouette"].idxmax(), 2)
        self.assertGreater(
            evaluation.loc[2, "Silhouette"], evaluation.loc[4, "Silhouette"]
        )
        self.assertLess(
            evaluation.loc[2, "Davies_Bouldin"],
            evaluation.loc[4, "Davies_Bouldin"],
        )


class CancellationObservations(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.customers = load_customers()
        cls.pairs = load_reviewed_transactions().pairs
        cls.windows = evaluation_windows(load_artifact())

    def test_segment_figures(self):
        table = flagged_by_segment(self.customers, self.pairs).set_index(
            "Segment"
        )
        self.assertEqual(table["FlaggedCustomers"].sum(), 10)
        self.assertEqual(
            table.loc["High-Value Loyal Customers", "FlaggedCustomers"], 8
        )
        self.assertEqual(table["LargeLines"].sum(), 16)
        self.assertAlmostEqual(table["LargeLineValue"].sum(), 281348.56, 2)
        self.assertAlmostEqual(
            table.loc["High-Value Loyal Customers", "LikelyCancelledValue"],
            228356.69, 2,
        )
        self.assertAlmostEqual(
            table["LikelyCancelledValue"].sum(), self.pairs["Value"].sum(), 4
        )

    def test_cohort_windows_split_the_disclosed_totals(self):
        table = cancellations_in_cohorts(self.pairs, self.windows)
        totals = table.groupby("Cohort")[["Lines", "Value"]].sum()
        disclosed = large_cancelled_lines(self.pairs, self.windows)

        for cohort in ["Training", "Testing"]:
            with self.subTest(cohort):
                self.assertEqual(
                    totals.loc[cohort, "Lines"], disclosed.loc[cohort, "Lines"]
                )
                self.assertAlmostEqual(
                    totals.loc[cohort, "Value"], disclosed.loc[cohort, "Value"]
                )

        self.assertAlmostEqual(totals.loc["Training", "Value"], 100692.00, 2)
        self.assertAlmostEqual(totals.loc["Testing", "Value"], 13512.96, 2)


if __name__ == "__main__":
    unittest.main()

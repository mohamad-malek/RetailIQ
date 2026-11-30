"""Model artifact, inference behaviour, inputs and historical results."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import joblib
import numpy as np
import pandas as pd
import streamlit as st

from services import data_service, prediction_service
from services.data_service import (
    load_customers,
    load_model_results,
    load_predictions,
    load_purchases,
    load_training_data,
)
from services.prediction_service import (
    DEFAULT_MODEL,
    FEATURES,
    MODEL_COLUMNS,
    TARGET,
    HistoryFilters,
    ModelError,
    TrainingReference,
    cohort_facts,
    error_summary,
    evaluation_windows,
    example_scenarios,
    historical_record,
    history_table,
    input_errors,
    input_warnings,
    load_artifact,
    predict,
    single_input,
    validate_artifact,
)
from tests.helpers import raw_rows


def bundle(**changes):
    """The real artifact content with selected entries replaced."""

    content = joblib.load(
        data_service.MODELS_PATH / prediction_service.MODEL_FILE
    )
    content.update(changes)

    return content


class ConstantModel:

    def __init__(self, value):
        self.value = value
        self.columns = None

    def predict(self, features):
        self.columns = list(features.columns)
        return np.full(len(features), self.value)


class ArtifactLoading(unittest.TestCase):

    def test_real_artifact_keeps_its_original_settings(self):
        artifact = load_artifact()

        self.assertEqual(artifact.features, ["Recency", "Frequency",
                                             "Monetary"])
        self.assertEqual(artifact.lookback_days, 180)
        self.assertEqual(artifact.forecast_days, 90)
        self.assertTrue(artifact.clip_negative)
        self.assertEqual(set(artifact.models), set(MODEL_COLUMNS))

        for model in artifact.models.values():
            self.assertEqual(list(model.feature_names_in_), FEATURES)

    def test_malformed_bundles_are_rejected(self):
        content = bundle()
        missing = dict(content)
        del missing["features"]
        refitted = ConstantModel(1)
        refitted.feature_names_in_ = ["Monetary", "Recency", "Frequency"]

        cases = {
            "expected bundle": [1, 2],
            "missing: features": missing,
            "features or order": bundle(
                features=["Monetary", "Recency", "Frequency"]
            ),
            "180-day": bundle(lookback_days=365),
            "set of models": bundle(models={"Other": ConstantModel(1)}),
            "different features": bundle(
                models={name: refitted for name in MODEL_COLUMNS}
            ),
            "cannot make predictions": bundle(
                models={name: object() for name in MODEL_COLUMNS}
            ),
            "target": bundle(target="Profit"),
        }

        for fragment, content in cases.items():
            with self.subTest(fragment):
                with self.assertRaisesRegex(ModelError, fragment):
                    validate_artifact(content)

    def broken_file(self, writer, fragment):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        writer(Path(folder.name, prediction_service.MODEL_FILE))

        with mock.patch.object(
            data_service, "MODELS_PATH", Path(folder.name)
        ):
            with self.assertRaisesRegex(ModelError, fragment):
                load_artifact()

    def test_missing_file(self):
        self.broken_file(lambda path: None, "missing")

    def test_unreadable_file(self):
        self.broken_file(
            lambda path: path.write_bytes(b"not a model"), "could not be loaded"
        )

    def test_models_that_no_longer_reproduce_the_export_are_rejected(self):
        changed = bundle(
            models={name: ConstantModel(5.0) for name in MODEL_COLUMNS}
        )
        self.broken_file(
            lambda path: joblib.dump(changed, path), "does not reproduce"
        )


class Inference(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.artifact = load_artifact()
        cls.test = load_predictions()

    def test_historical_predictions_are_reproduced(self):
        predictions, _ = predict(self.artifact, self.test)
        official = load_model_results().set_index("Model")
        actual = self.test[TARGET]

        for name, column in MODEL_COLUMNS.items():
            with self.subTest(name):
                self.assertLess(
                    (predictions[name] - self.test[column]).abs().max(), 1e-6
                )
                error = predictions[name] - actual
                self.assertAlmostEqual(
                    error.abs().mean(), official.loc[name, "MAE"], 6
                )
                self.assertAlmostEqual(
                    np.sqrt((error ** 2).mean()), official.loc[name, "RMSE"], 6
                )
                r2 = 1 - (error ** 2).sum() / (
                    (actual - actual.mean()) ** 2
                ).sum()
                self.assertAlmostEqual(r2, official.loc[name, "R2"], 6)

    def test_default_model_has_the_lowest_test_mae(self):
        official = load_model_results()
        best = official.loc[official["MAE"].idxmin(), "Model"]

        self.assertEqual(DEFAULT_MODEL, best)

    def test_columns_are_put_into_the_fitted_order(self):
        sample = self.test.head(20)
        shuffled = sample[["Monetary", "CustomerID", "Recency", "Frequency"]]

        expected, _ = predict(self.artifact, sample)
        result, _ = predict(self.artifact, shuffled)

        pd.testing.assert_frame_equal(result, expected)

        spies = {name: ConstantModel(1.0) for name in MODEL_COLUMNS}
        artifact = validate_artifact(bundle(models=spies))
        predict(artifact, shuffled)

        for spy in spies.values():
            self.assertEqual(spy.columns, FEATURES)

        with self.assertRaisesRegex(ValueError, "Frequency"):
            predict(self.artifact, sample[["Recency", "Monetary"]])

    def test_negative_output_is_clipped_to_zero(self):
        predictions, raw = predict(self.artifact, single_input(1, 1, 1.0))

        self.assertLess(raw.loc[0, DEFAULT_MODEL], 0)
        self.assertEqual(predictions.loc[0, DEFAULT_MODEL], 0)
        self.assertTrue((predictions >= 0).all().all())

        unclipped = validate_artifact(
            bundle(clip_negative_predictions=False)
        )
        result, _ = predict(unclipped, single_input(1, 1, 1.0))
        self.assertLess(result.loc[0, DEFAULT_MODEL], 0)

    def test_impossible_feature_rows_are_rejected(self):
        for row in [(0, 1, 10), (181, 1, 10), (5, 0, 10), (5, 1, 0)]:
            with self.subTest(row), self.assertRaises(ValueError):
                predict(self.artifact, single_input(*row))


class FeatureSeparation(unittest.TestCase):
    """Full-period segmentation RFM and 180-day features must not mix."""

    def test_both_cohorts_are_rebuilt_from_the_stated_windows(self):
        purchases = load_purchases()
        windows = evaluation_windows(load_artifact()).set_index("Cohort")

        for cohort, export in [("Training", load_training_data()),
                               ("Testing", load_predictions())]:
            with self.subTest(cohort):
                window = windows.loc[cohort]
                dates = purchases["InvoiceDate"]
                history = purchases[
                    (dates >= window["HistoryStart"])
                    & (dates < window["Cutoff"])
                ]
                future = purchases[
                    (dates >= window["Cutoff"])
                    & (dates < window["TargetEnd"])
                ]
                features = history.groupby("CustomerID").agg(
                    Last=("InvoiceDate", "max"),
                    Frequency=("InvoiceNo", "nunique"),
                    Monetary=("TotalPrice", "sum"),
                )
                features["Recency"] = (
                    window["Cutoff"] - features["Last"].dt.normalize()
                ).dt.days
                features[TARGET] = future.groupby("CustomerID")[
                    "TotalPrice"
                ].sum().reindex(features.index, fill_value=0)
                export = export.set_index("CustomerID").loc[features.index]

                self.assertEqual(len(features), len(export))

                for column in [*FEATURES, TARGET]:
                    self.assertTrue(
                        np.allclose(features[column], export[column]), column
                    )

    def test_window_boundaries(self):
        windows = evaluation_windows(load_artifact()).set_index("Cohort")
        expected = {
            "Training": ("2010-12-14", "2011-06-12", "2011-09-10"),
            "Testing": ("2011-03-14", "2011-09-10", "2011-12-09"),
        }

        for cohort, dates in expected.items():
            self.assertEqual(
                list(windows.loc[cohort]),
                [pd.Timestamp(value) for value in dates],
            )

        # Training outcomes end where testing outcomes begin.
        self.assertEqual(
            windows.loc["Training", "TargetEnd"],
            windows.loc["Testing", "Cutoff"],
        )

    def test_full_period_values_differ_from_the_model_features(self):
        full = load_customers().set_index("CustomerID")
        record = historical_record("12347", load_predictions())

        self.assertEqual(
            (full.loc["12347", "Frequency"], record["Frequency"]), (7, 3)
        )
        self.assertNotAlmostEqual(
            full.loc["12347", "Monetary"], record["Monetary"]
        )
        self.assertIsNone(historical_record("12346", load_predictions()))

    def test_full_period_table_cannot_be_used_as_model_input(self):
        with self.assertRaisesRegex(ValueError, "180-day"):
            predict(load_artifact(), load_customers())


class SimulatorInputs(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.training = load_training_data()
        cls.reference = TrainingReference(cls.training)

    def test_logically_impossible_values(self):
        self.assertEqual(input_errors(1, 1, 0.01), [])
        self.assertEqual(input_errors(180, 500, 1e6), [])

        for values in [(0, 1, 5), (181, 1, 5), (1.5, 1, 5), (None, 1, 5),
                       (5, 0, 5), (5, 2.5, 5), (5, None, 5), (5, 1, 0),
                       (5, 1, -1), (5, 1, None), (5, 1, float("nan"))]:
            with self.subTest(values):
                self.assertTrue(input_errors(*values))

    def warnings(self, *values):
        return " ".join(input_warnings(*values, self.reference))

    def test_typical_values_raise_no_warning(self):
        self.assertEqual(self.warnings(45, 2, 479.5), "")

    def test_values_outside_the_training_range(self):
        text = self.warnings(1, 100, 200_000.0)

        for name in FEATURES:
            self.assertIn(f"{name} ", text)

        self.assertIn("Random Forest cannot go beyond", text)

    def test_unusual_combinations(self):
        self.assertIn("per invoice", self.warnings(30, 1, 9000.0))
        self.assertIn("same day", self.warnings(180, 5, 1500.0))
        self.assertIn("Few or no training customers",
                      self.warnings(175, 40, 15000.0))

    def test_ranges_come_from_the_training_export(self):
        self.assertEqual(self.reference.size, len(self.training))

        for name in FEATURES:
            self.assertEqual(
                self.reference.minimum[name], self.training[name].min()
            )
            self.assertEqual(
                self.reference.median[name], self.training[name].median()
            )

    def test_examples_are_real_plausible_training_rows(self):
        scenarios = example_scenarios(self.training)
        rows = set(zip(
            self.training["Recency"], self.training["Frequency"],
            self.training["Monetary"].round(2),
        ))

        self.assertEqual(len(scenarios), 5)

        for scenario in scenarios:
            values = (scenario.recency, scenario.frequency, scenario.monetary)
            with self.subTest(scenario.name):
                self.assertIn(values, rows)
                self.assertEqual(input_errors(*values), [])
                self.assertEqual(input_warnings(*values, self.reference), [])


class HistoricalResults(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.test = load_predictions()

    def test_error_summary_agrees_with_the_official_mae(self):
        summary = error_summary(self.test).set_index("Model")
        official = load_model_results().set_index("Model")

        for name in MODEL_COLUMNS:
            self.assertAlmostEqual(
                summary.loc[name, "MeanAbsoluteError"],
                official.loc[name, "MAE"], 6,
            )

    def test_history_filters_match_an_independent_selection(self):
        filters = HistoryFilters(
            outcome="No purchase", recency=(None, 30), monetary=(500.0, None)
        )
        expected = {
            r["CustomerID"] for r in raw_rows("test_predictions.csv")
            if float(r[TARGET]) == 0 and int(r["Recency"]) <= 30
            and float(r["Monetary"]) >= 500
        }
        table = history_table(self.test, DEFAULT_MODEL, filters)

        self.assertTrue(expected)
        self.assertEqual(set(table["CustomerID"]), expected)
        self.assertTrue(
            np.allclose(table["Error"], table["Predicted_Linear"])
        )
        self.assertTrue((table["AbsoluteError"] >= 0).all())

    def test_purchased_again_and_empty_result(self):
        bought = history_table(
            self.test, "Random Forest",
            HistoryFilters(outcome="Purchased again"),
        )
        self.assertTrue((bought[TARGET] > 0).all())

        nothing = history_table(
            self.test, DEFAULT_MODEL, HistoryFilters(id_query="zzz")
        )
        self.assertTrue(nothing.empty)
        self.assertIn("AbsoluteError", nothing)

    def test_cohort_facts(self):
        training = load_training_data()
        facts = cohort_facts(training, self.test)

        self.assertEqual(
            facts["shared_customers"],
            len(set(training["CustomerID"]) & set(self.test["CustomerID"])),
        )
        self.assertEqual(
            (facts["train_customers"], facts["test_customers"]), (2630, 2783)
        )
        self.assertGreater(facts["train_zero_pct"], 50)


if __name__ == "__main__":
    unittest.main()

"""Supplementary cancellation sensitivity summary (notebook 06 exports)."""

import csv
import unittest
from pathlib import Path
from unittest import mock

import streamlit as st

from services import data_service
from services.data_service import DataError, load_sensitivity_table
from services.evaluation_service import cancellation_robustness, conclusions_hold
from tests.helpers import PROJECT_ROOT
from tests.test_app_phase2 import PageTest


SENSITIVITY_PATH = PROJECT_ROOT / "outputs" / "sensitivity"
LINEAR = "Multiple Linear Regression"


def csv_rows(filename):
    """Rows read with the csv module only, as an independent reference."""

    with open(SENSITIVITY_PATH / filename, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def exports():

    return [
        load_sensitivity_table(name) for name in [
            "scenario_summary.csv", "segmentation_comparison.csv",
            "predictive_model_comparison.csv", "hypothesis_comparison.csv",
        ]
    ]


class Summary(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.exports = exports()
        cls.table = cancellation_robustness(*cls.exports).set_index("Scenario")

    def test_reported_figures(self):
        a, b = self.table.loc["A"], self.table.loc["B"]

        self.assertEqual(a["ExcludedLines"], 16)
        self.assertEqual(round(a["ExcludedValue"], 2), 281348.56)
        self.assertEqual(f"{a['AdjustedRandIndex']:.3f}", "0.993")
        self.assertEqual(f"{a['LinearMAE']:.2f}", "615.80")

        self.assertEqual(b["ExcludedLines"], 2120)
        self.assertEqual(round(b["ExcludedValue"], 2), 356895.48)
        self.assertEqual(f"{b['AdjustedRandIndex']:.3f}", "0.943")
        self.assertEqual(f"{b['LinearMAE']:.2f}", "612.27")

        for scenario in ["A", "B"]:
            row = self.table.loc[scenario]
            with self.subTest(scenario):
                self.assertEqual(row["BestModel"], LINEAR)
                self.assertTrue(row["SameRanking"])
                self.assertTrue(row["RFMSupported"])
                self.assertFalse(row["H4Supported"])

        self.assertTrue(conclusions_hold(self.table.reset_index(), LINEAR))

    def test_matches_the_csv_files(self):
        summary = {r["Scenario"]: r for r in csv_rows("scenario_summary.csv")}
        agreement = {
            r["Scenario"]: r for r in csv_rows("segmentation_comparison.csv")
        }
        models = csv_rows("predictive_model_comparison.csv")
        tests = csv_rows("hypothesis_comparison.csv")

        for scenario in ["A", "B"]:
            row = self.table.loc[scenario]
            own = {
                r["Model"]: float(r["MAE"]) for r in models
                if r["Scenario"] == scenario
                and r["Evaluation"].startswith("Own")
            }
            saved = next(
                float(r["MAE"]) for r in models
                if r["Scenario"] == scenario and r["Combination"] == "O-O-adj"
                and r["Model"] == LINEAR
            )
            decisions = {
                r["Hypothesis"]: r["Decision"] for r in tests
                if r["Scenario"] == scenario
            }

            with self.subTest(scenario):
                self.assertEqual(
                    row["ExcludedLines"],
                    int(summary[scenario]["ExcludedLines"]),
                )
                self.assertAlmostEqual(
                    row["ExcludedValue"],
                    float(summary[scenario]["ExcludedGrossValueGBP"]),
                )
                self.assertAlmostEqual(
                    row["AdjustedRandIndex"],
                    float(agreement[scenario]["AdjustedRandIndex"]),
                )
                self.assertEqual(
                    row["ChangedUnchangedRFM"],
                    int(agreement[scenario]["ChangedSegmentWithUnchangedRFM"]),
                )
                self.assertAlmostEqual(row["LinearMAE"], own[LINEAR])
                self.assertEqual(row["BestModel"], min(own, key=own.get))
                self.assertAlmostEqual(
                    row["SavedLinearMAEAdjustedTarget"], saved
                )
                self.assertEqual(
                    row["RFMSupported"],
                    all(decisions[h] == "Reject H0"
                        for h in ["H1", "H2", "H3"]),
                )
                self.assertEqual(
                    row["H4Supported"], decisions["H4"] == "Reject H0"
                )

    def test_changed_conclusions_are_detected(self):
        table = self.table.reset_index()

        for column, value in [
            ("BestModel", "Random Forest"), ("RFMSupported", False),
            ("H4Supported", True),
        ]:
            changed = table.copy()
            changed.loc[1, column] = value
            with self.subTest(column):
                self.assertFalse(conclusions_hold(changed, LINEAR))

    def test_a_missing_scenario_is_rejected(self):
        scenarios, segmentation, models, hypotheses = self.exports

        with self.assertRaisesRegex(ValueError, "scenario B"):
            cancellation_robustness(
                scenarios, segmentation[segmentation["Scenario"] != "B"],
                models, hypotheses,
            )

        with self.assertRaisesRegex(ValueError, "H1–H4"):
            cancellation_robustness(
                scenarios, segmentation, models,
                hypotheses[hypotheses["Hypothesis"] != "H4"],
            )

    def test_missing_folder_raises_a_data_error(self):
        with mock.patch.object(
            data_service, "SENSITIVITY_PATH", Path("/nonexistent/sensitivity")
        ):
            with self.assertRaisesRegex(DataError, "sensitivity/"):
                load_sensitivity_table("scenario_summary.csv")


class EvaluationPage(PageTest):

    page = "evaluation"

    def test_summary_table_and_caveats(self):
        at = self.open()
        table = next(
            d.value for d in at.dataframe
            if "AdjustedRandIndex" in d.value.columns
        ).set_index("Scenario")

        self.assertEqual(list(table.index), ["A", "B"])
        self.assertEqual(list(table["ExcludedLines"]), [16, 2120])
        self.assertEqual(set(table["BestModel"]), {LINEAR})
        self.assertEqual(
            set(table["Hypotheses"]), {"H1–H3 supported; H4 not supported"}
        )

        text = " ".join(self.text(at).split())
        for phrase in [
            "Supplementary analysis · notebook 06",
            "Not the official results",
            "Multiple Linear Regression remains the best observed model in "
            "both scenarios",
            "H1–H3 remain supported and H4 remains not supported",
            "Inferred, not confirmed.",
            "Adjusted target definitions.",
            "A lower MAE is not evidence of a better model.",
            "already scores £619.03 (A) and £616.14 (B)",
            "The original analytical results remain the official primary "
            "results.",
            "not net revenue or profit",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, text)

    def test_official_results_stay_primary(self):
        at = self.open()
        values = self.metrics(at)

        # The headline model metrics remain the official exports.
        self.assertEqual(values["Linear MAE"], "£623.41")
        self.assertEqual(values["Linear R²"], "0.592")

    def test_missing_supplementary_files_keep_the_page_working(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

        with mock.patch.object(
            data_service, "SENSITIVITY_PATH", Path("/nonexistent/sensitivity")
        ):
            at = self.open_app("evaluation")

        self.assert_healthy(at)
        self.assertEqual(len(at.error), 0)
        self.assertEqual(self.metrics(at)["Linear MAE"], "£623.41")

        text = " ".join(self.text(at).split())
        self.assertIn(
            "Supplementary cancellation sensitivity results unavailable", text
        )
        self.assertIn("The supplementary results could not be read", text)


if __name__ == "__main__":
    unittest.main()

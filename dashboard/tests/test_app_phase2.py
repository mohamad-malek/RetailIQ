"""AppTest coverage of Customer Intelligence and Predictive Intelligence."""

import io
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd
import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from services import data_service
from services.prediction_service import load_artifact, predict, single_input
from tests.helpers import raw_rows
from tests.test_app import DashboardTest, money


LINEAR = "Multiple Linear Regression"
ESTIMATE = "Estimated 90-Day Gross Value"

ID_TEXT = {"CustomerID": str, "InvoiceNo": str, "StockCode": str}


class PageTest(DashboardTest):
    """Opens a page while recording what every download button would produce."""

    page = None

    def setUp(self):
        self.downloads = {}

        def record(container, label, data=None, **kwargs):
            self.downloads[kwargs["key"]] = (data, kwargs["file_name"])
            return False

        patcher = mock.patch.object(DeltaGenerator, "download_button", record)
        patcher.start()
        self.addCleanup(patcher.stop)

    def open(self):
        at = self.open_app(self.page)
        self.assert_healthy(at)
        return at

    def csv(self, key):
        generate, _ = self.downloads[key]
        return pd.read_csv(io.BytesIO(generate()), dtype=ID_TEXT)

    def text(self, at):
        elements = [*at.markdown, *at.caption, *at.info, *at.warning]
        return " ".join(element.value for element in elements).replace("\\", "")


class CustomerIntelligence(PageTest):

    page = "customers"

    def test_segmentation_overview(self):
        at = self.open()
        values = self.metrics(at)

        self.assertEqual(at.title[0].value, "Customer Intelligence")
        self.assertEqual(values["Purchasing Customers"], "4,334")
        self.assertEqual(values["Customer Segments"], "4")
        self.assertEqual(values["Historical Gross Value"], "£8.74M")
        self.assertEqual(values["High-Value Segment Share"], "64.38%")
        # shares, PCA map and RFM box plot; no profile chart yet
        self.assertEqual(len(at.get("plotly_chart")), 3)
        text = self.text(at)
        self.assertIn("entire population", text)
        self.assertIn("does not guarantee", text)
        self.assertIn("Choose a Customer ID", text)

        for metric in ["Frequency", "Monetary", "Recency"]:
            at.segmented_control(key="ci_rfm_metric").set_value(metric).run()
            self.assert_healthy(at)

    def test_explorer_filters_summary_export_and_reset(self):
        at = self.open()
        self.assertTrue(at.button(key="ce_reset").disabled)

        segment = "Established Repeat Customers"
        at.multiselect(key="ce_segments_0").set_value([segment])
        at.number_input(key="ce_recency_max_0").set_value(60)
        at.number_input(key="ce_monetary_min_0").set_value(1000.0).run()
        self.assert_healthy(at)

        expected = [
            r for r in raw_rows("segmented_customers.csv")
            if r["Segment"] == segment and int(r["Recency"]) <= 60
            and float(r["Monetary"]) >= 1000
        ]
        values = self.metrics(at)
        value = sum(float(r["Monetary"]) for r in expected)

        self.assertEqual(values["Customers Selected"], f"{len(expected):,}")
        self.assertEqual(values["Selected Gross Value"], money(value))
        self.assertIn(
            f"{len(expected) / 4334 * 100:.2f}% of all customers",
            self.text(at),
        )

        export = self.csv("ce_export")
        self.assertTrue(
            self.downloads["ce_export"][1].endswith("_filtered.csv")
        )
        self.assertEqual(
            set(export["CustomerID"]), {r["CustomerID"] for r in expected}
        )
        self.assertIn("Monetary_FullPeriodGrossGBP", export)
        self.assertNotIn("Monetary", export)
        self.assertEqual(set(export["Segment"]), {segment})
        self.assertTrue(
            export["Monetary_FullPeriodGrossGBP"].is_monotonic_decreasing
        )

        at.button(key="ce_reset").click().run()
        self.assertEqual(at.multiselect(key="ce_segments_1").value, [])
        self.assertIsNone(at.number_input(key="ce_recency_max_1").value)
        self.assertEqual(self.metrics(at)["Customers Selected"], "4,334")

    def test_explorer_id_search_priority_and_sort(self):
        at = self.open()
        at.text_input(key="ce_id_0").set_value("1234")
        at.multiselect(key="ce_priorities_0").set_value(["Very High"])
        at.selectbox(key="ce_sort_0").set_value("Customer ID")
        at.toggle(key="ce_ascending_0").set_value(True).run()
        self.assert_healthy(at)

        export = self.csv("ce_export")
        self.assertTrue(export["CustomerID"].str.contains("1234").all())
        self.assertEqual(
            set(export["RetentionPriority_Heuristic"]), {"Very High"}
        )
        self.assertTrue(export["CustomerID"].is_monotonic_increasing)

    def test_explorer_empty_result_and_reversed_range(self):
        at = self.open()
        self.downloads.clear()  # keep only buttons drawn by the next run
        at.text_input(key="ce_id_0").set_value("nobody").run()

        self.assert_healthy(at)
        self.assertEqual(self.metrics(at)["Customers Selected"], "0")
        self.assertEqual(self.metrics(at)["Median Monetary"], "—")
        self.assertIn("No customers match", self.text(at))
        self.assertNotIn("ce_export", self.downloads)

        at.number_input(key="ce_recency_min_0").set_value(50)
        at.number_input(key="ce_recency_max_0").set_value(10).run()
        self.assertEqual(len(at.exception), 0)
        self.assertIn("minimum is greater", at.error[0].value)

    def test_customer_360_for_a_flagged_customer(self):
        at = self.open()
        at.selectbox(key="c360_customer").set_value("16446").run()
        self.assert_healthy(at)
        values = self.metrics(at)

        self.assertEqual(values["Recency"], "1 day")
        self.assertEqual(values["Frequency (Invoices)"], "2")
        self.assertEqual(
            values["Monetary (Gross Value)"], "£168,472.50"
        )
        self.assertEqual(values["Average Value per Invoice"], "£84,236.25")
        self.assertEqual(values["First Purchase"], "18 May 2011")
        self.assertEqual(values["Last Purchase"], "09 Dec 2011")
        # The separate 180-day record must show different values.
        self.assertEqual(values["180-Day Monetary"], "£2.90")
        self.assertEqual(values["180-Day Recency"], "115 days")
        self.assertEqual(values["Actual Next-90-Day Value"], "£0.00")

        self.assertEqual(len(at.warning), 1)
        self.assertIn("168,469.60", self.text(at))
        self.assertIn("cutoff 10 Sep 2011", self.text(at))

        purchases = self.csv("c360_export_purchases")
        self.assertEqual(set(purchases["CustomerID"]), {"16446"})
        self.assertAlmostEqual(purchases["TotalPrice"].sum(), 168472.5, 2)
        self.assertIn("Likely match", set(purchases["CancellationReview"]))

        negatives = self.csv("c360_export_negative_lines")
        self.assertEqual(list(negatives["InvoiceNo"]), ["C581484"])
        self.assertEqual(list(negatives["CustomerID"]), ["16446"])
        self.assertIn(
            "How the cancellation review works",
            [expander.label for expander in at.expander],
        )

        profile = self.csv("c360_export_profile").set_index("Field")["Value"]
        self.assertEqual(profile["Segment"], "High-Value Loyal Customers")
        self.assertEqual(
            self.downloads["c360_export_profile"][1],
            "retailiq_customer_16446_profile.csv",
        )

    def test_customer_outside_the_test_cohort(self):
        at = self.open()
        at.selectbox(key="c360_customer").set_value("12346").run()
        self.assert_healthy(at)

        self.assertEqual(len(at.warning), 1)
        self.assertIn("Not part of the test cohort", self.text(at))
        self.assertNotIn("180-Day Monetary", self.metrics(at))

    def test_ordinary_customer_has_no_warning(self):
        at = self.open()
        at.selectbox(key="c360_customer").set_value("12347").run()
        self.assert_healthy(at)
        values = self.metrics(at)

        self.assertEqual(len(at.warning), 0)
        self.assertEqual(values["Frequency (Invoices)"], "7")
        self.assertEqual(values["180-Day Frequency"], "3")
        self.assertEqual(values["Monetary (Gross Value)"],
                         "£4,310.00")
        self.assertEqual(values["180-Day Monetary"], "£1,603.68")

    def test_selected_customer_survives_navigation(self):
        at = self.open()
        at.selectbox(key="c360_customer").set_value("12347").run()
        self.go_to(at, "predictions")
        self.go_to(at, "customers")

        self.assert_healthy(at)
        self.assertEqual(at.selectbox(key="c360_customer").value, "12347")

    def test_page_still_works_without_the_prediction_model(self):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)

        with mock.patch.object(
            data_service, "MODELS_PATH", Path("/nonexistent")
        ):
            at = self.open()
            at.selectbox(key="c360_customer").set_value("12347").run()

        self.assert_healthy(at)
        self.assertIn("could not be loaded", self.text(at))
        self.assertNotIn("180-Day Monetary", self.metrics(at))


class PredictiveIntelligence(PageTest):

    page = "predictions"

    def expected(self, recency, frequency, monetary, model=LINEAR):
        predictions, _ = predict(
            load_artifact(), single_input(recency, frequency, monetary)
        )
        return money(predictions.loc[0, model])

    def inputs(self, at):
        return tuple(
            at.number_input(key=f"sim_{name}").value
            for name in ["recency", "frequency", "monetary"]
        )

    def test_performance_and_methodology(self):
        at = self.open()
        values = self.metrics(at)

        self.assertEqual(at.title[0].value, "Predictive Intelligence")
        self.assertEqual(values["Best Observed by Test MAE"],
                         "Linear regression")
        self.assertEqual(values["Test MAE"], "£623.41")
        self.assertEqual(values["Test RMSE"], "£2,809.27")
        self.assertEqual(values["Test R²"], "0.592")

        text = " ".join(self.text(at).split())
        for phrase in [
            "not independently validated", "2,188 of 2,783",
            "predicts £0 for every customer", "excluding the cutoff day",
            "excludes its end date",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, text)

        windows = at.dataframe[0].value
        self.assertEqual(
            list(windows["Cutoff"]), ["12 Jun 2011", "10 Sep 2011"]
        )

        for model in ["Random Forest", "Median Baseline"]:
            at.segmented_control(key="pi_diagnostic_model").set_value(model)
            at.toggle(key="pi_log_scale").set_value(False).run()
            self.assert_healthy(at)

    def test_history_explorer_filters_export_and_reset(self):
        at = self.open()
        at.selectbox(key="ph_outcome_0").set_value("No purchase")
        at.number_input(key="ph_recency_max_0").set_value(30).run()
        self.assert_healthy(at)

        expected = {
            r["CustomerID"] for r in raw_rows("test_predictions.csv")
            if float(r["FuturePurchaseValue"]) == 0 and int(r["Recency"]) <= 30
        }
        self.assertEqual(
            self.metrics(at)["Customers Selected"], f"{len(expected):,}"
        )

        export = self.csv("ph_export")
        self.assertEqual(set(export["CustomerID"]), expected)
        self.assertEqual(set(export["ActualNext90d_GBP"]), {0.0})
        self.assertIn("Recency_180d", export)
        self.assertEqual(set(export["ErrorModel"]), {LINEAR})
        self.assertTrue(export["AbsoluteError"].is_monotonic_decreasing)

        at.button(key="ph_reset").click().run()
        self.assertEqual(self.metrics(at)["Customers Selected"], "2,783")
        self.assertEqual(self.metrics(at)["MAE in Selection"], "£623.41")

    def test_history_explorer_empty_result(self):
        at = self.open()
        self.downloads.clear()  # keep only buttons drawn by the next run
        at.text_input(key="ph_id_0").set_value("nobody").run()

        self.assert_healthy(at)
        self.assertIn("No test customers match", self.text(at))
        self.assertNotIn("ph_export", self.downloads)

    def test_simulator_runs_the_real_model(self):
        at = self.open()

        self.assertEqual(self.inputs(at), (45, 2, 479.5))
        self.assertEqual(
            self.metrics(at)[ESTIMATE], self.expected(45, 2, 479.5)
        )
        text = " ".join(self.text(at).split())
        self.assertIn("not a confidence interval", text)

        at.number_input(key="sim_recency").set_value(10)
        at.number_input(key="sim_frequency").set_value(6)
        at.number_input(key="sim_monetary").set_value(2500.0).run()
        self.assert_healthy(at)
        self.assertEqual(
            self.metrics(at)[ESTIMATE], self.expected(10, 6, 2500.0)
        )

        at.segmented_control(key="sim_model").set_value("Random Forest").run()
        self.assertEqual(
            self.metrics(at)[ESTIMATE],
            self.expected(10, 6, 2500.0, "Random Forest"),
        )

    def test_simulator_reports_clipping_and_unusual_inputs(self):
        at = self.open()
        at.number_input(key="sim_recency").set_value(1)
        at.number_input(key="sim_frequency").set_value(1)
        at.number_input(key="sim_monetary").set_value(1.0).run()
        self.assert_healthy(at)

        self.assertEqual(self.metrics(at)[ESTIMATE], "£0.00")
        self.assertIn("raw model output was -£", self.text(at))
        warnings = " ".join(w.value for w in at.warning)
        self.assertIn("outside the training range", warnings)

    def test_scenarios_and_reset(self):
        at = self.open()

        for position in range(5):
            at.button(key=f"sim_scenario_{position}").click().run()
            self.assert_healthy(at)
            self.assertEqual(len(at.warning), 0)
            self.assertEqual(
                self.metrics(at)[ESTIMATE], self.expected(*self.inputs(at))
            )

        at.button(key="sim_reset").click().run()
        self.assertEqual(self.inputs(at), (45, 2, 479.5))

    def test_simulator_inputs_survive_navigation(self):
        at = self.open()
        at.number_input(key="sim_recency").set_value(99).run()
        self.go_to(at, "customers")
        self.go_to(at, "predictions")

        self.assert_healthy(at)
        self.assertEqual(at.number_input(key="sim_recency").value, 99)

    def test_missing_model_shows_a_message(self):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)

        with mock.patch.object(
            data_service, "MODELS_PATH", Path("/nonexistent")
        ):
            at = self.open_app("predictions")

        self.assertEqual(len(at.exception), 0)
        self.assertIn("purchase", at.error[0].value)
        self.assertEqual(len(at.number_input), 0)


if __name__ == "__main__":
    unittest.main()

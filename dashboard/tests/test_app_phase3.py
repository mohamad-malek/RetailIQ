"""AppTest coverage of Marketing Strategy, Model Evaluation, Data Quality
Center and About & Methodology."""

import csv
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import streamlit as st

from services import data_service
from tests.helpers import TABLES_PATH, raw_rows
from tests.test_app import money, numbers
from tests.test_app_phase2 import PageTest


VIP = "High-Value Loyal Customers"
WINBACK = "Inactive Low-Value Customers"

PAGES = ["marketing", "evaluation", "data-quality", "methodology"]


def segment_rows(segment):

    return [r for r in raw_rows("segmented_customers.csv")
            if r["Segment"] == segment]


class MarketingStrategy(PageTest):

    page = "marketing"

    def brief(self):
        generate, name = self.downloads["cp_export_brief"]
        return generate().decode("utf-8"), name

    def test_strategy_overview_and_templates(self):
        at = self.open()
        self.assertEqual(at.title[0].value, "Marketing Strategy")
        text = " ".join(self.text(at).split())

        for phrase in [
            "not a churn probability", "proposed strategies, not measured "
            "outcomes", "VIP Retention Campaign", "Customer Growth Campaign",
            "Next Purchase Campaign", "Win-Back Campaign",
            "have not been tested on this data", "Why this segment",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, text)

        overview = at.dataframe[0].value
        self.assertEqual(list(overview["Segment"])[0], VIP)
        self.assertEqual(overview["Customers"].sum(), 4334)

        indicators = next(
            d.value for d in at.dataframe if "Measured value" in d.value
        )
        self.assertEqual(set(indicators["Measured value"]), {"Not measured"})

    def test_default_vip_audience_and_review_warning(self):
        at = self.open()
        values = self.metrics(at)
        members = segment_rows(VIP)

        self.assertEqual(values["Audience Size"], "699")
        self.assertEqual(values["Share of All Customers"], "16.13%")
        self.assertEqual(
            values["Historical Gross Value"],
            money(sum(float(r["Monetary"]) for r in members)),
        )
        self.assertEqual(values["Flagged for Review"], "8")
        self.assertEqual(values["Median Monetary"], "£3,683.26")
        self.assertEqual(len(at.warning), 1)
        self.assertIn("flagged for review", at.warning[0].value)
        self.assertIn("not a confirmed cancellation", at.warning[0].value)
        self.assertIn("denominator 4,334", self.text(at))
        self.assertTrue(at.button(key="cp_reset").disabled)

        export = self.csv("cp_export_audience")
        self.assertEqual(set(export["CustomerID"]),
                         {r["CustomerID"] for r in members})
        self.assertEqual(
            int(export["ReviewFlag_ExceptionalLikelyCancellation"].sum()), 8
        )
        self.assertEqual(set(export["Status"]), {"Proposed - not sent"})

    def test_exclusion_keeps_segment_membership(self):
        at = self.open()
        at.toggle(key="cp_exclude_0").set_value(True).run()
        self.assert_healthy(at)

        values = self.metrics(at)
        self.assertEqual(values["Audience Size"], "691")
        self.assertEqual(values["Flagged for Review"], "0")
        self.assertEqual(len(at.warning), 0)
        self.assertIn("remain members of their official segment",
                      self.text(at))

        export = self.csv("cp_export_audience")
        self.assertNotIn("16446", set(export["CustomerID"]))
        self.assertEqual(set(export["Segment_Official"]), {VIP})

    def test_refined_limited_audience_and_exports(self):
        at = self.open()
        at.text_input(key="cp_name").set_value("Spring VIP 2026")
        at.number_input(key="cp_recency_max_0").set_value(30)
        at.multiselect(key="cp_priorities_0").set_value(["Very High"])
        at.number_input(key="cp_limit_0").set_value(50).run()
        self.assert_healthy(at)

        eligible = sorted(
            (r for r in segment_rows(VIP) if int(r["Recency"]) <= 30),
            key=lambda r: (-float(r["Monetary"]), r["CustomerID"]),
        )
        expected = eligible[:50]

        self.assertEqual(self.metrics(at)["Audience Size"], "50")
        export = self.csv("cp_export_audience")
        self.assertEqual(list(export["CustomerID"]),
                         [r["CustomerID"] for r in expected])
        self.assertEqual(set(export["CampaignName"]), {"Spring VIP 2026"})
        self.assertEqual(
            self.downloads["cp_export_audience"][1],
            "retailiq_campaign_spring_vip_2026_audience.csv",
        )

        funnel = next(d.value for d in at.dataframe if "Stage" in d.value)
        self.assertEqual(list(funnel["Customers"]),
                         [699, len(eligible), len(eligible), 50])

        brief, name = self.brief()
        self.assertEqual(name, "retailiq_campaign_spring_vip_2026_brief.md")
        for phrase in [
            "# Campaign brief: Spring VIP 2026", "Recency at most 30 days",
            "Retention priority: Very High",
            "Limited to the first 50 customers",
            "**Customers in audience:** 50", "proposed, not sent",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, brief)

        self.assertFalse(at.button(key="cp_reset").disabled)
        at.button(key="cp_reset").click().run()
        self.assertEqual(self.metrics(at)["Audience Size"], "699")
        self.assertIsNone(at.number_input(key="cp_limit_1").value)

    def test_switching_template_selects_its_segment(self):
        at = self.open()
        at.selectbox(key="cp_template").set_value("Win-Back Campaign").run()
        self.assert_healthy(at)

        self.assertEqual(
            at.multiselect(key="cp_segments_winback_0").value, [WINBACK]
        )
        self.assertEqual(self.metrics(at)["Audience Size"], "1,598")

        at.multiselect(key="cp_segments_winback_0").set_value(
            [WINBACK, VIP]
        ).run()
        warning = " ".join(w.value for w in at.warning)
        self.assertIn("Audience outside the recommended segment", warning)
        self.assertIn("may not match this campaign's objective", warning)
        self.assertEqual(self.metrics(at)["Audience Size"], "2,297")

    def test_empty_selection_and_reversed_range(self):
        at = self.open()
        self.downloads.clear()
        at.multiselect(key="cp_segments_vip_0").set_value([]).run()
        self.assert_healthy(at)
        self.assertIn("Select at least one official segment", self.text(at))
        self.assertNotIn("cp_export_audience", self.downloads)

        at.multiselect(key="cp_segments_vip_0").set_value([VIP])
        at.number_input(key="cp_recency_min_0").set_value(400).run()
        self.assert_healthy(at)
        self.assertEqual(self.metrics(at)["Audience Size"], "0")
        self.assertEqual(self.metrics(at)["Median Recency"], "—")
        self.assertIn("No customers meet these settings", self.text(at))

        at.number_input(key="cp_recency_max_0").set_value(10).run()
        self.assertEqual(len(at.exception), 0)
        self.assertIn("minimum is greater", at.error[0].value)

    def test_planner_settings_survive_navigation(self):
        at = self.open()
        at.text_input(key="cp_name").set_value("Kept")
        at.number_input(key="cp_limit_0").set_value(20).run()
        self.go_to(at, "evaluation")
        self.go_to(at, "marketing")

        self.assert_healthy(at)
        self.assertEqual(at.text_input(key="cp_name").value, "Kept")
        self.assertEqual(self.metrics(at)["Audience Size"], "20")


class ModelEvaluation(PageTest):

    page = "evaluation"

    def test_official_results_and_wording(self):
        at = self.open()
        values = self.metrics(at)

        self.assertEqual(at.title[0].value, "Model Evaluation")
        self.assertEqual(values["Assignments Reproduced"], "100.00%")
        self.assertEqual(values["Silhouette (K = 4)"], "0.336")
        self.assertEqual(values["Linear MAE"], "£623.41")
        self.assertEqual(values["Linear RMSE"], "£2,809.27")
        self.assertEqual(values["Linear R²"], "0.592")
        self.assertEqual(values["Adjusted Rand Index"], "0.779")
        self.assertEqual(values["Customers Removed"], "44")

        text = " ".join(self.text(at).split())
        for phrase in [
            "business-oriented compromise", "**not** statistically optimal",
            "best silhouette is at K = 2 (0.433, against 0.336",
            "PCA is for display only",
            "not independent new-customer validation",
            "2,188 of 2,783", "RMSE is 4.5 times MAE",
            "50.3% of training customers bought nothing",
            "conditional associations",
            "no analysis that isolates why",
            "ρ = -0.317", "Random Forest superiority was not supported",
            "not the probability that a hypothesis is true",
            "Association is not causation",
            "could not be applied when making real predictions",
            "Not part of the official analysis",
            "their size is estimated in the supplementary analysis below",
            "The original analytical results remain the official primary "
            "results",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, text)

        labels = [expander.label for expander in at.expander]
        self.assertIn(
            "Reproduction check: 13 of 13 published figures recomputed "
            "exactly", labels,
        )

    def test_hypothesis_table(self):
        at = self.open()
        table = next(
            d.value for d in at.dataframe if "Research hypothesis" in d.value
        ).set_index("Hypothesis")

        self.assertEqual(list(table.index), ["H1", "H2", "H3", "H4"])
        self.assertEqual(
            list(table["Decision"]),
            ["Reject H0"] * 3 + ["Fail to reject H0"],
        )
        self.assertEqual(table.loc["H4", "Conclusion"],
                         "Hypothesis not supported")
        self.assertIn("-£74.79 to -£18.01", table.loc["H4", "Observed"])
        self.assertEqual(table.loc["H4", "p-value"], "0.9959")
        self.assertEqual(table.loc["H1", "Adjusted p-value"], "3.59e-66")
        self.assertEqual(set(table["α"]), {"0.05"})

    def test_charts_use_the_exported_values(self):
        at = self.open()
        specs = [json.loads(c.proto.spec) for c in at.get("plotly_chart")]

        silhouette = next(
            s for s in specs
            if s["layout"].get("yaxis", {}).get("title", {}).get("text", "")
            .startswith("Silhouette")
        )
        expected = [float(r["Silhouette"])
                    for r in raw_rows_table("cluster_evaluation.csv")]
        self.assertEqual(
            [round(v, 10) for v in numbers(silhouette["data"][0]["y"])],
            [round(v, 10) for v in expected],
        )

        bootstrap = next(
            s for s in specs
            if s["layout"].get("xaxis", {}).get("title", {}).get("text", "")
            .startswith("Mean difference")
        )
        self.assertEqual(len(numbers(bootstrap["data"][0]["x"])), 10_000)

    def test_model_selector(self):
        at = self.open()

        for model in ["Random Forest", "Median Baseline"]:
            at.segmented_control(key="me_model").set_value(model).run()
            self.assert_healthy(at)

    def test_missing_segmentation_model_shows_a_message(self):
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)

        with mock.patch.object(
            data_service, "MODELS_PATH", Path("/nonexistent")
        ):
            at = self.open_app("evaluation")

        self.assertEqual(len(at.exception), 0)
        self.assertIn("kmeans_model.joblib",
                      at.error[0].value.replace("\\", ""))
        self.assertEqual(len(at.metric), 0)

    def test_invalid_hypothesis_export_shows_a_message(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)

        for path in TABLES_PATH.glob("*.csv"):
            shutil.copy(path, folder.name)

        Path(folder.name, "rfm_hypothesis_results.csv").write_text(
            "Hypothesis,Feature\nH1,Recency\n", encoding="utf-8"
        )

        with mock.patch.object(data_service, "TABLES_PATH", Path(folder.name)):
            at = self.open_app("evaluation")

        self.assertEqual(len(at.exception), 0)
        self.assertIn("missing expected column", at.error[0].value)
        self.assertIn("rfm_hypothesis_results.csv",
                      at.error[0].value.replace("\\", ""))


def raw_rows_table(filename):

    with open(TABLES_PATH / filename, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


class DataQualityCenter(PageTest):

    page = "data-quality"

    def test_dataset_issues_and_cleaning(self):
        at = self.open()
        values = self.metrics(at)

        self.assertEqual(at.title[0].value, "Data Quality Center")
        self.assertEqual(values["Raw Transaction Records"], "541,909")
        self.assertEqual(values["Fields"], "8")
        self.assertEqual(values["First Purchase Date"], "01 Dec 2010")
        self.assertEqual(values["Last Purchase Date"], "09 Dec 2011")
        self.assertEqual(values["Eligible Purchase Lines"], "391,153")
        self.assertEqual(values["Purchasing Customers"], "4,334")
        self.assertEqual(values["Purchase Invoices"], "18,402")
        self.assertEqual(values["Products"], "3,660")
        self.assertEqual(values["Countries"], "37")
        self.assertEqual(values["Absolute Value"], "£471,750.71")

        text = " ".join(self.text(at).split())
        for phrase in [
            "must not be added together", "The difference of 43 records",
            "2,477 had already been removed", "counts are mutually exclusive",
            "operational heuristic, not a statistical rule",
            "no field linking", "Partial and split returns",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, text)

        self.assertIn(
            "Reconciliation: 17 of 17 checks passed",
            [expander.label for expander in at.expander],
        )

    def test_waterfall_matches_the_cleaning_exports(self):
        at = self.open()
        specs = [json.loads(c.proto.spec) for c in at.get("plotly_chart")]
        waterfall = next(s for s in specs if "base" in s["data"][0])
        trace = waterfall["data"][0]

        self.assertEqual(trace["x"][0], "Raw records")
        self.assertEqual(trace["x"][-1], "Eligible purchases")
        heights = [int(v) for v in numbers(trace["y"])]
        bases = [int(v) for v in numbers(trace["base"])]
        self.assertEqual(heights[0], 541909)
        self.assertEqual(heights[-1], 391153)
        self.assertIn(401564, heights)  # preprocessed subtotal
        # Removal and set-aside bars sit between the three totals.
        self.assertEqual(heights[5], 401564)
        self.assertEqual(sum(heights[1:5]) + sum(heights[6:8]),
                         541909 - 391153)
        self.assertEqual(bases[-1], 0)
        self.assertEqual(bases[7], 391153)

    def test_threshold_changes_the_exceptional_selection(self):
        at = self.open()
        self.assertEqual(
            self.metrics(at)["Likely Matches ≥ Threshold"], "16"
        )

        at.number_input(key="dq_threshold").set_value(5000.0).run()
        self.assert_healthy(at)

        from services.data_service import load_reviewed_transactions
        pairs = load_reviewed_transactions().pairs
        expected = pairs[pairs["Value"] >= 5000]

        self.assertEqual(
            self.metrics(at)["Likely Matches ≥ Threshold"],
            f"{len(expected):,}",
        )
        export = self.csv("dq_export_exceptional")
        self.assertEqual(len(export), len(expected))
        self.assertEqual(
            self.downloads["dq_export_exceptional"][1],
            "retailiq_exceptional_lines_5000gbp.csv",
        )

    def test_negative_line_explorer(self):
        at = self.open()
        at.multiselect(key="dq_statuses_0").set_value(["Likely match"]).run()
        self.assert_healthy(at)
        self.assertIn("2,120 of 8,506 negative lines", self.text(at))

        export = self.csv("dq_export_negatives")
        self.assertEqual(len(export), 2120)
        self.assertEqual(set(export["CancellationReview"]), {"Likely match"})
        self.assertTrue(
            self.downloads["dq_export_negatives"][1].endswith("_filtered.csv")
        )

        self.downloads.clear()
        at.text_input(key="dq_id_0").set_value("nobody").run()
        self.assert_healthy(at)
        self.assertIn("No negative lines match", self.text(at))
        self.assertNotIn("dq_export_negatives", self.downloads)

        at.button(key="dq_reset").click().run()
        self.assertIn("8,506 of 8,506 negative lines", self.text(at))

    def test_exports(self):
        at = self.open()
        self.assertEqual(len(self.csv("dq_export_stages")), 6)
        self.assertEqual(len(self.csv("dq_export_excluded")), 1905)
        self.assertEqual(len(self.csv("dq_export_issues")), 9)
        self.assertEqual(len(self.csv("dq_export_negatives")), 8506)


class AboutAndMethodology(PageTest):

    page = "methodology"

    def test_reference_content(self):
        at = self.open()
        self.assertEqual(at.title[0].value, "About & Methodology")
        text = " ".join(self.text(at).split())

        for phrase in [
            "E-Commerce Marketing Decision Support Through RFM-Based Customer "
            "Segmentation and Future Purchase-Value Prediction",
            "Mohamad Malek", "Ali Al Mosawi", "Lebanese University",
            "https://doi.org/10.24432/C5BW33", "CC BY 4.0",
            "pounds sterling (GBP)", "541,909 transaction lines",
            "01 December 2010", "09 December 2011",
            "Segment customers with K-Means", "Out of scope",
            "never be fed into the prediction models",
            "did not decide the segments", "Mean Absolute Error (primary)",
            "Holm", "paired bootstrap",
            "reads but never changes the analytical files",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, text)

        crisp = next(d.value for d in at.dataframe if "Phase" in d.value)
        self.assertEqual(len(crisp), 6)
        distinctions = next(d.value for d in at.dataframe if "Is not" in d.value)
        self.assertEqual(
            set(distinctions["Is not"]),
            {"180-day predictive RFM", "Net revenue and profit",
             "Measured campaign outcomes", "Current customer behaviour"},
        )
        versions = next(
            d.value for d in at.dataframe if "Installed version" in d.value
        ).set_index("Component")["Installed version"]
        self.assertEqual(versions["streamlit"], st.__version__)


class Phase3Pages(PageTest):

    def test_no_page_is_a_placeholder_any_more(self):
        at = self.open_app()

        for page in PAGES:
            with self.subTest(page):
                self.go_to(at, page)
                self.assert_healthy(at)
                self.assertNotIn(
                    "planned for a later development phase",
                    " ".join(i.value for i in at.info),
                )

    def test_missing_tables_show_a_message_on_every_new_page(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

        with mock.patch.object(
            data_service, "TABLES_PATH", Path("/nonexistent/tables")
        ):
            at = self.open_app()

            for page in PAGES:
                with self.subTest(page):
                    self.go_to(at, page)
                    self.assertEqual(len(at.exception), 0)
                    self.assertIn("Required data file is missing",
                                  at.error[0].value)

    def test_missing_processed_files_show_a_message(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

        with mock.patch.object(
            data_service, "PROCESSED_PATH", Path("/nonexistent/processed")
        ):
            at = self.open_app()

            for page in ["marketing", "data-quality"]:
                with self.subTest(page):
                    self.go_to(at, page)
                    self.assertEqual(len(at.exception), 0)
                    self.assertIn("missing", at.error[0].value)


if __name__ == "__main__":
    unittest.main()

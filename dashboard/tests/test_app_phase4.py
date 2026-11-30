"""Regression tests for the Phase 4 quality audit (v1.0 Academic Edition)."""

import unittest
from unittest import mock

from components import navigation
from tests.test_app_phase2 import PageTest
from views.methodology import ACADEMIC_DETAILS, WORKFLOW


ALL_PAGES = [
    "", "purchases", "customers", "predictions", "marketing", "evaluation",
    "data-quality", "methodology",
]

VIP = "High-Value Loyal Customers"
WINBACK = "Inactive Low-Value Customers"

# Widest values and labels that fit a KPI card in a four-column row at the
# configured metric font size without being cut off with "…".
MAX_VALUE_LENGTH = 17
MAX_LABEL_LENGTH = 28

# Wording that overstated the evidence in earlier versions.
FORBIDDEN_PHRASES = [
    "later cancelled", "later reversed", "Large cancelled purchases",
    "Lowest test MAE", "were cancelled",
]

ACADEMIC_MARKERS = [
    "MIS-DA-08", "Research project", "Lebanese University", "Fall 2026",
    "Ali Al Mosawi", "Mohamad Malek",
]


class SidebarAndNavigation(PageTest):

    def test_sidebar_shows_the_product_identity_only(self):
        at = self.open_app()
        self.assert_healthy(at)
        sidebar = " ".join(c.value for c in at.sidebar.caption)

        for line in [
            "Marketing Intelligence Platform",
            "Data source: UCI Online Retail",
            "Historical data: 2010–2011",
            "RetailIQ · v1.0",
            "Understand. Predict. Decide.",
        ]:
            with self.subTest(line):
                self.assertIn(line, sidebar)

        for marker in ACADEMIC_MARKERS + ["v1.3"]:
            with self.subTest(marker):
                self.assertNotIn(marker, sidebar)

    def test_navigation_is_always_fully_expanded(self):
        captured = {}

        def fake_navigation(pages, **kwargs):
            captured.update(kwargs, pages=pages)
            return mock.Mock()

        with mock.patch.object(navigation.st, "navigation", fake_navigation):
            navigation.build_navigation()

        self.assertIs(captured["expanded"], True)
        self.assertEqual(
            sum(len(pages) for pages in captured["pages"].values()), 8
        )

    def test_academic_details_appear_only_on_the_methodology_page(self):
        at = self.open_app()

        for page in ALL_PAGES:
            with self.subTest(page or "overview"):
                self.go_to(at, page)
                self.assert_healthy(at)
                text = self.text(at)

                if page == "methodology":
                    for _, value in ACADEMIC_DETAILS:
                        self.assertIn(value, text)
                else:
                    for marker in ["Lebanese University", "Ali Al Mosawi"]:
                        self.assertNotIn(marker, text)


class PageQuality(PageTest):

    def visit_all(self):
        at = self.open_app()

        for page in ALL_PAGES:
            self.go_to(at, page)
            self.assert_healthy(at)
            yield page or "overview", at

        self.go_to(at, "customers")

        for customer in ["16446", "12346", "12347"]:
            at.selectbox(key="c360_customer").set_value(customer).run()
            yield f"customer {customer}", at

    def test_kpi_values_and_labels_fit_their_cards(self):
        for page, at in self.visit_all():
            for metric in at.metric:
                with self.subTest(page=page, label=metric.label):
                    self.assertLessEqual(len(metric.value), MAX_VALUE_LENGTH)
                    self.assertLessEqual(len(metric.label), MAX_LABEL_LENGTH)

    def test_no_page_uses_overstated_wording(self):
        for page, at in self.visit_all():
            text = " ".join(self.text(at).split()).lower()

            for phrase in FORBIDDEN_PHRASES:
                with self.subTest(page=page, phrase=phrase):
                    self.assertNotIn(phrase.lower(), text)


class Methodology(PageTest):

    page = "methodology"

    def test_workflow_cards_name_the_next_stage(self):
        at = self.open()
        text = " ".join(self.text(at).split())
        titles = [title for _, title, _, _ in WORKFLOW]

        self.assertEqual(len(titles), 6)
        self.assertEqual(titles[-1], "Marketing decisions")

        for current, following in zip(titles, titles[1:]):
            with self.subTest(current):
                self.assertIn(f"Next: **{following}**", text)

        self.assertIn("Final output of the research workflow", text)
        badges = [f"Step {n} of 6" for n in range(1, 7)]
        for badge in badges:
            self.assertIn(badge, text)

    def test_academic_identity_and_edition(self):
        at = self.open()
        text = " ".join(self.text(at).split())

        for label, value in ACADEMIC_DETAILS:
            with self.subTest(label):
                self.assertIn(f"**{label}:** {value}", text)

        self.assertIn(
            "E-Commerce Marketing Decision Support Through RFM-Based Customer "
            "Segmentation and Future Purchase-Value Prediction", text
        )
        self.assertIn("RetailIQ v1.0 — Academic Edition", text)
        self.assertIn("following development version v1.3", text)
        self.assertIn("Not a production release", text)
        self.assertIn("Best observed model by test MAE", text)
        self.assertIn("not the statistical optimum", text)
        self.assertIn("was **not supported**", text)


class CampaignWarnings(PageTest):

    page = "marketing"

    def test_template_segment_alone_has_no_mismatch_warning(self):
        at = self.open()
        at.selectbox(key="cp_template").set_value("Win-Back Campaign").run()
        self.assert_healthy(at)

        warnings = " ".join(w.value for w in at.warning)
        self.assertNotIn("outside the recommended segment", warnings)
        self.assertEqual(self.metrics(at)["Flagged for Review"], "0")

    def test_extra_segment_produces_a_contextual_warning(self):
        at = self.open()
        at.selectbox(key="cp_template").set_value("Win-Back Campaign").run()
        at.multiselect(key="cp_segments_winback_0").set_value(
            [WINBACK, VIP]
        ).run()
        self.assert_healthy(at)

        warning = next(
            w.value for w in at.warning
            if "outside the recommended segment" in w.value
        )
        for phrase in [
            "Win-Back Campaign is designed for Inactive Low-Value Customers",
            "objective: Customer Reactivation",
            "High-Value Loyal Customers (official objective: Customer "
            "Retention)",
            "699 audience customer(s) may not match",
            "allowed for a deliberate custom audience",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, warning)

        # Custom audiences stay possible, and the brief records them.
        self.assertEqual(self.metrics(at)["Audience Size"], "2,297")
        generate, _ = self.downloads["cp_export_brief"]
        brief = generate().decode("utf-8")
        self.assertIn("Customers outside the intended segment:** 699", brief)
        self.assertIn("custom audience", brief)

    def test_flag_warning_states_the_uncertainty(self):
        at = self.open()
        warning = next(w.value for w in at.warning if "flagged" in w.value)
        self.assertIn("inferred, not a confirmed cancellation", warning)


class KeyFindings(PageTest):

    def test_evaluation_findings(self):
        at = self.open_app("evaluation")
        self.assert_healthy(at)
        text = " ".join(self.text(at).split())

        self.assertNotIn("not yet performed", text)

        for phrase in [
            "Four segments are a business-oriented compromise",
            "Multiple Linear Regression is the best observed model by test "
            "MAE",
            "H1, H2, H3 supported", "H4 not supported",
            "Supplementary cancellation sensitivity: main conclusions "
            "unchanged",
            "ARI 0.993 and 0.943",
            "*likely* (not confirmed)",
            "The official results remain the primary results",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, text)

    def test_data_quality_findings(self):
        at = self.open_app("data-quality")
        self.assert_healthy(at)
        text = " ".join(self.text(at).split())

        self.assertIn("391,153 of 541,909 raw records (72.2%)", text)
        self.assertIn("Missing CustomerID is the largest issue", text)
        self.assertIn("2,120 negative lines have a likely match", text)
        self.assertIn("not confirmed cancellations", text)


if __name__ == "__main__":
    unittest.main()

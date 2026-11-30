"""Campaign templates, audience eligibility, review flags and exports."""

import unittest
from datetime import date

import pandas as pd

from services.campaign_service import (
    AUDIENCE_COLUMNS,
    INDICATORS,
    TEMPLATES,
    AudienceFilters,
    audience_export,
    audience_summary,
    build_audience,
    campaign_brief,
    rationale,
    review_flags,
    slug,
    template_for_segment,
)
from services.customer_service import SEGMENTS, review_candidates
from services.data_service import (
    load_customers,
    load_reviewed_transactions,
    load_segments,
)
from tests.helpers import raw_rows


VIP = "High-Value Loyal Customers"


class CampaignData(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.customers = load_customers()
        cls.summary = load_segments()
        cls.pairs = load_reviewed_transactions().pairs
        cls.flags = review_flags(cls.customers, cls.pairs)
        cls.rows = raw_rows("segmented_customers.csv")

    def audience(self, **settings):
        return build_audience(
            self.customers, self.flags, AudienceFilters(**settings)
        )


class Templates(CampaignData):

    def test_one_template_per_official_segment(self):
        self.assertEqual(len(TEMPLATES), 4)
        self.assertEqual({t.segment for t in TEMPLATES}, set(SEGMENTS))
        self.assertEqual(
            [t.name for t in TEMPLATES],
            ["VIP Retention Campaign", "Customer Growth Campaign",
             "Next Purchase Campaign", "Win-Back Campaign"],
        )

    def test_every_template_is_complete_and_uses_defined_indicators(self):
        for template in TEMPLATES:
            with self.subTest(template.name):
                self.assertTrue(template.goal)
                self.assertGreaterEqual(len(template.channels), 2)
                self.assertGreaterEqual(len(template.actions), 3)
                self.assertTrue(set(template.indicators) <= set(INDICATORS))
                self.assertIn(
                    "Incremental difference vs. control", template.indicators
                )

    def test_rationale_quotes_the_official_segment_figures(self):
        text = rationale(template_for_segment(VIP), self.summary)
        self.assertIn("699 customers", text)
        self.assertIn("16.1% of all customers", text)
        self.assertIn("64.4% of historical gross purchase value", text)
        self.assertIn("9 days", text)
        self.assertIn("£3,683.26", text)

        winback = rationale(
            template_for_segment("Inactive Low-Value Customers"), self.summary
        )
        self.assertIn("1 invoice,", winback)  # singular for a median of 1

    def test_indicators_have_definitions_but_no_values(self):
        for name, definition in INDICATORS.items():
            with self.subTest(name):
                self.assertTrue(definition.endswith("."))
                self.assertNotRegex(definition, r"\d+(\.\d+)?%")


class Eligibility(CampaignData):

    def test_template_default_is_exactly_the_official_segment(self):
        for template in TEMPLATES:
            with self.subTest(template.name):
                audience = self.audience(segments=(template.segment,))
                expected = {
                    r["CustomerID"] for r in self.rows
                    if r["Segment"] == template.segment
                }
                self.assertEqual(set(audience.selected["CustomerID"]), expected)
                self.assertEqual(len(audience.members), len(expected))

    def test_filters_match_an_independent_selection(self):
        audience = self.audience(
            segments=("Established Repeat Customers", VIP),
            priorities=("High",),
            recency=(10, 90),
            frequency=(3, None),
            monetary=(None, 5000.0),
        )
        expected = {
            r["CustomerID"] for r in self.rows
            if r["Segment"] in ("Established Repeat Customers", VIP)
            and r["Retention_Priority"] == "High"
            and 10 <= int(r["Recency"]) <= 90
            and int(r["Frequency"]) >= 3
            and float(r["Monetary"]) <= 5000
        }
        self.assertEqual(set(audience.selected["CustomerID"]), expected)
        self.assertGreater(len(expected), 0)

    def test_sort_and_size_limit(self):
        audience = self.audience(segments=(VIP,), limit=10)
        top = sorted(
            (r for r in self.rows if r["Segment"] == VIP),
            key=lambda r: (-float(r["Monetary"]), r["CustomerID"]),
        )[:10]
        self.assertEqual(
            list(audience.selected["CustomerID"]),
            [r["CustomerID"] for r in top],
        )

        recent = self.audience(
            segments=(VIP,), sort_column="Recency", ascending=True, limit=5
        )
        self.assertTrue(recent.selected["Recency"].is_monotonic_increasing)
        self.assertEqual(len(recent.selected), 5)

    def test_funnel_only_narrows(self):
        audience = self.audience(
            segments=(VIP,), recency=(None, 30), exclude_flagged=True,
            limit=100,
        )
        counts = list(audience.funnel()["Customers"])
        self.assertEqual(counts, sorted(counts, reverse=True))
        self.assertEqual(counts[0], 699)
        self.assertEqual(counts[-1], 100)

    def test_selection_never_changes_official_assignments(self):
        before = self.customers.copy()
        self.audience(
            segments=tuple(SEGMENTS), exclude_flagged=True, limit=3
        )
        pd.testing.assert_frame_equal(self.customers, before)


class ReviewIntegration(CampaignData):

    def test_flags_match_the_cancellation_review(self):
        flagged = set(self.flags.loc[self.flags["ReviewFlag"], "CustomerID"])
        expected = set(review_candidates(self.customers, self.pairs)["CustomerID"])
        self.assertEqual(flagged, expected)
        self.assertEqual(len(flagged), 10)
        self.assertIn("16446", flagged)
        self.assertIn("12346", flagged)

        likely = self.flags.set_index("CustomerID")["LikelyCancelledValue"]
        self.assertAlmostEqual(likely.sum(), self.pairs["Value"].sum(), 4)

    def test_exclusion_removes_only_flagged_customers(self):
        kept = self.audience(segments=(VIP,))
        excluded = self.audience(segments=(VIP,), exclude_flagged=True)

        removed = set(kept.selected["CustomerID"]) - set(
            excluded.selected["CustomerID"]
        )
        self.assertEqual(len(removed), 8)
        self.assertTrue(
            self.flags.set_index("CustomerID").loc[list(removed), "ReviewFlag"]
            .all()
        )
        self.assertFalse(excluded.selected["ReviewFlag"].any())
        # Excluded customers keep their official segment.
        self.assertEqual(
            set(self.customers.set_index("CustomerID").loc[list(removed),
                                                           "Segment"]),
            {VIP},
        )

        stats = audience_summary(excluded, self.customers, VIP)
        self.assertEqual(stats["flagged"], 0)
        self.assertEqual(stats["flagged_excluded"], 8)


class Summary(CampaignData):

    def test_denominators_are_explicit(self):
        audience = self.audience(segments=(VIP,), recency=(None, 7))
        stats = audience_summary(audience, self.customers, VIP)
        selected = audience.selected

        self.assertEqual(stats["population"], 4334)
        self.assertEqual(stats["segment_members"], 699)
        self.assertAlmostEqual(
            stats["share_of_population"], len(selected) / 4334 * 100
        )
        self.assertAlmostEqual(
            stats["share_of_members"], len(selected) / 699 * 100
        )
        self.assertAlmostEqual(
            stats["share_of_value"],
            selected["Monetary"].sum() / self.customers["Monetary"].sum() * 100,
        )
        self.assertEqual(stats["median_recency"], selected["Recency"].median())

    def test_default_vip_audience_matches_the_segment_summary(self):
        stats = audience_summary(
            self.audience(segments=(VIP,)), self.customers, VIP
        )
        row = self.summary.set_index("Segment").loc[VIP]

        self.assertEqual(stats["customers"], row["Customers"])
        self.assertAlmostEqual(stats["value"], row["Total_Monetary"], 2)
        self.assertAlmostEqual(stats["share_of_value"], row["Monetary_Share"])
        self.assertEqual(stats["median_monetary"], row["Monetary_Median"])
        self.assertEqual(stats["flagged"], 8)
        self.assertEqual(stats["outside_template"], 0)

    def test_empty_audience_has_no_invented_medians(self):
        stats = audience_summary(
            self.audience(segments=(VIP,), recency=(400, None)),
            self.customers, VIP,
        )
        self.assertEqual(stats["customers"], 0)
        self.assertEqual(stats["value"], 0.0)
        self.assertIsNone(stats["median_recency"])
        self.assertIsNone(stats["median_monetary"])

    def test_customers_outside_the_template_segment_are_counted(self):
        audience = self.audience(segments=(VIP, "Recent Low-Value Customers"))
        stats = audience_summary(audience, self.customers, VIP)
        self.assertEqual(stats["outside_template"], 878)


class Exports(CampaignData):

    def test_audience_export(self):
        template = TEMPLATES[0]
        audience = self.audience(segments=(VIP,), limit=25)
        export = audience_export(audience, template, "Spring VIP")

        self.assertEqual(len(export), 25)
        self.assertEqual(
            list(export.columns),
            ["CampaignName", "CampaignTemplate", "Status",
             *AUDIENCE_COLUMNS.values()],
        )
        self.assertEqual(set(export["Status"]), {"Proposed - not sent"})
        self.assertEqual(set(export["Segment_Official"]), {VIP})
        self.assertEqual(
            list(export["CustomerID"]), list(audience.selected["CustomerID"])
        )
        for column in export.columns:
            self.assertNotRegex(column.lower(), "email|phone|address|contact")

    def test_brief_contents(self):
        template = TEMPLATES[0]
        filters = AudienceFilters(
            segments=(VIP,), recency=(None, 30), monetary=(1000.0, None),
            exclude_flagged=True, limit=200,
        )
        audience = build_audience(self.customers, self.flags, filters)
        stats = audience_summary(audience, self.customers, VIP)
        brief = campaign_brief(
            "Spring VIP", template, filters, self.summary, stats,
            date(2011, 12, 9), date(2026, 11, 29),
        )

        for phrase in [
            "# Campaign brief: Spring VIP",
            "29 November 2026", "proposed, not sent",
            "VIP Retention Campaign", VIP, "Customer Retention",
            "Provide VIP benefits and personalized retention offers",
            "Recency at most 30 days", "Monetary £ at least 1,000",
            "excluded", "Limited to the first 200 customers",
            f"**Customers in audience:** {stats['customers']:,}",
            "Share of all 4,334 purchasing customers",
            "official members of the selected segment(s):** ",
            f"£{stats['value']:,.2f}",
            "historical data up to 09 December 2011",
            "(not measured)", "control group",
            "No response rate, ROI, profit, churn probability or lifetime "
            "value has been estimated",
            "not net revenue or profit", "no contact details",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, brief)

        for name in template.indicators:
            self.assertIn(INDICATORS[name], brief)

    def test_brief_for_an_empty_audience(self):
        filters = AudienceFilters(segments=(VIP,), recency=(400, None))
        audience = build_audience(self.customers, self.flags, filters)
        brief = campaign_brief(
            "Empty", TEMPLATES[0], filters, self.summary,
            audience_summary(audience, self.customers, VIP),
            date(2011, 12, 9), date(2026, 11, 29),
        )
        self.assertIn("**Customers in audience:** 0", brief)
        self.assertIn("not available (empty audience)", brief)

    def test_file_names(self):
        self.assertEqual(slug("Spring VIP – 2026!"), "spring_vip_2026")
        self.assertEqual(slug("   "), "campaign")
        self.assertLessEqual(len(slug("x" * 200)), 60)


if __name__ == "__main__":
    unittest.main()

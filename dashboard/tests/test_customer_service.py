"""Segment assignments, explorer filtering and Customer 360 aggregation."""

import unittest
from collections import defaultdict

import joblib
import numpy as np
import pandas as pd

from services.cancellation_service import (
    AMBIGUOUS,
    LIKELY,
    REVIEW_COLUMN,
    review_cancellations,
)
from services.customer_service import (
    PRIORITY_ORDER,
    SEGMENTS,
    CustomerFilters,
    build_profile,
    filter_customers,
    profile_export,
    review_candidates,
    review_notice,
    segment_breakdown,
    segment_overview,
    selection_summary,
    sort_customers,
    validate_customers,
)
from services.data_service import (
    MODELS_PATH,
    DataError,
    load_customers,
    load_observation_window,
    load_reviewed_transactions,
    load_segments,
)
from services.export_service import to_csv_bytes
from services.filtering import range_errors
from services.purchase_service import product_catalog
from tests.helpers import lines, raw_rows, reference_totals


class SegmentAssignments(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.customers = validate_customers(load_customers())
        cls.summary = load_segments().set_index("Segment")

    def test_four_named_segments_with_official_sizes_and_values(self):
        groups = self.customers.groupby("Segment")

        self.assertEqual(set(groups.groups), set(SEGMENTS))
        self.assertEqual(len(self.customers), 4334)

        for segment, members in groups:
            official = self.summary.loc[segment]
            with self.subTest(segment):
                self.assertEqual(len(members), official["Customers"])
                self.assertAlmostEqual(
                    members["Monetary"].sum(), official["Total_Monetary"], 2
                )
                for name in ["Recency", "Frequency", "Monetary"]:
                    self.assertAlmostEqual(
                        members[name].median(), official[f"{name}_Median"], 6
                    )
                for column in ["Retention_Priority", "Marketing_Objective",
                               "Marketing_Action"]:
                    self.assertEqual(
                        set(members[column]), {official[column]}
                    )

    def test_assignments_agree_with_the_saved_kmeans_artifact(self):
        artifact = joblib.load(MODELS_PATH / "kmeans_model.joblib")
        scaled = artifact["scaler"].transform(
            np.log1p(self.customers[artifact["features"]])
        )
        labels = artifact["model"].predict(scaled)
        names = [artifact["segment_names"][label] for label in labels]

        self.assertEqual(names, list(self.customers["Segment"]))

    def test_invalid_customer_tables_are_rejected(self):
        duplicated = pd.concat([self.customers.head(1)] * 2)
        renamed = self.customers.head(1).assign(Segment="VIP")
        priority = self.customers.head(1).assign(Retention_Priority="Urgent")

        for frame in [duplicated, renamed, priority]:
            with self.assertRaises(DataError):
                validate_customers(frame)


class Explorer(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.customers = load_customers()

    def reference(self, keep):
        """IDs selected by a plain csv-module predicate."""

        return {
            row["CustomerID"]
            for row in raw_rows("segmented_customers.csv")
            if keep(row)
        }

    def ids(self, **kwargs):
        selected = filter_customers(self.customers, CustomerFilters(**kwargs))
        return set(selected["CustomerID"])

    def test_no_filter_keeps_everyone(self):
        self.assertEqual(len(self.ids()), 4334)

    def test_each_filter_matches_an_independent_selection(self):
        cases = [
            (dict(segments=(SEGMENTS[0],)),
             lambda r: r["Segment"] == SEGMENTS[0]),
            (dict(priorities=("High", "Low")),
             lambda r: r["Retention_Priority"] in ("High", "Low")),
            (dict(id_query="1234"), lambda r: "1234" in r["CustomerID"]),
            (dict(recency=(10, 30)),
             lambda r: 10 <= int(r["Recency"]) <= 30),
            (dict(frequency=(5, None)), lambda r: int(r["Frequency"]) >= 5),
            (dict(monetary=(None, 100.0)),
             lambda r: float(r["Monetary"]) <= 100),
            (dict(segments=(SEGMENTS[1],), recency=(None, 60),
                  monetary=(1000.0, 2000.0)),
             lambda r: r["Segment"] == SEGMENTS[1] and int(r["Recency"]) <= 60
             and 1000 <= float(r["Monetary"]) <= 2000),
        ]

        for kwargs, keep in cases:
            with self.subTest(kwargs):
                expected = self.reference(keep)
                self.assertTrue(expected)
                self.assertEqual(self.ids(**kwargs), expected)

    def test_search_text_is_literal_and_empty_results_are_allowed(self):
        self.assertEqual(self.ids(id_query=".*"), set())
        self.assertEqual(self.ids(recency=(9999, None)), set())

    def test_filtering_never_changes_assignments(self):
        before = self.customers.copy()
        selected = filter_customers(
            self.customers, CustomerFilters(recency=(1, 50))
        )
        original = before.set_index("CustomerID")["Segment"]

        self.assertTrue(self.customers.equals(before))
        self.assertTrue(
            (selected.set_index("CustomerID")["Segment"]
             == original.loc[selected["CustomerID"]]).all()
        )

    def test_reversed_ranges_are_reported(self):
        messages = range_errors({"Recency": (5, 1), "Frequency": (1, None)})

        self.assertEqual(len(messages), 1)
        self.assertTrue(messages[0].startswith("Recency"))

    def test_sorting(self):
        by_priority = sort_customers(
            self.customers, "Retention_Priority", True
        )
        ranks = by_priority["Retention_Priority"].map(PRIORITY_ORDER.index)

        self.assertTrue(ranks.is_monotonic_increasing)
        self.assertEqual(
            by_priority["Retention_Priority"].iloc[0], "Very High"
        )
        top = sort_customers(self.customers, "Monetary", False)
        self.assertEqual(top["CustomerID"].iloc[0], "14646")
        ties = sort_customers(self.customers, "Recency", True)
        first = ties[ties["Recency"] == ties["Recency"].iloc[0]]
        self.assertTrue(first["CustomerID"].is_monotonic_increasing)

    def test_shares_use_the_stated_denominators(self):
        selected = filter_customers(
            self.customers, CustomerFilters(recency=(1, 30))
        )
        summary = selection_summary(selected, self.customers)
        table = segment_breakdown(selected, self.customers)

        self.assertAlmostEqual(
            summary["customer_share"], len(selected) / 4334 * 100
        )
        self.assertAlmostEqual(
            summary["value_share"],
            selected["Monetary"].sum() / self.customers["Monetary"].sum() * 100,
        )
        self.assertAlmostEqual(table["ShareOfSelectionPct"].sum(), 100)

        for row in table.itertuples():
            total = (self.customers["Segment"] == row.Segment).sum()
            self.assertEqual(row.SegmentTotal, total)
            self.assertAlmostEqual(
                row.ShareOfSegmentPct, row.Selected / total * 100
            )

    def test_empty_selection_summary_has_no_invented_medians(self):
        summary = selection_summary(self.customers.iloc[0:0], self.customers)

        self.assertEqual(summary["customers"], 0)
        self.assertEqual(summary["value_share"], 0)
        self.assertIsNone(summary["median_monetary"])


class Customer360(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.customers = load_customers()
        cls.review = load_reviewed_transactions()
        cls.window = load_observation_window()
        cls.catalog = product_catalog(
            cls.review.purchases, cls.review.negatives
        )

    def profile(self, customer_id):
        return build_profile(
            customer_id, self.customers, self.review, self.catalog,
            self.window,
        )

    def test_profile_matches_an_independent_calculation(self):
        for customer_id in ["12347", "14646", "16446", "12346", "17850"]:
            with self.subTest(customer_id):
                profile = self.profile(customer_id)
                rows = [
                    r for r in raw_rows("cleaned_purchases.csv")
                    if r["CustomerID"] == customer_id
                ]
                dates = sorted(r["InvoiceDate"] for r in rows)
                value = sum(float(r["TotalPrice"]) for r in rows)

                self.assertEqual(len(profile.purchases), len(rows))
                self.assertAlmostEqual(profile.gross_value, value, 2)
                self.assertEqual(
                    profile.invoices, len({r["InvoiceNo"] for r in rows})
                )
                self.assertAlmostEqual(
                    profile.value_per_invoice, value / profile.invoices, 2
                )
                self.assertEqual(str(profile.first_purchase), dates[0])
                self.assertEqual(str(profile.last_purchase), dates[-1])
                self.assertAlmostEqual(
                    profile.monthly["GrossValue"].sum(), value, 2
                )
                self.assertAlmostEqual(
                    profile.monthly["LikelyCancelled"].sum(),
                    profile.likely_value, 2,
                )
                self.assertTrue(
                    profile.products["Invoices"].is_monotonic_decreasing
                )

    def test_every_profile_basis_equals_the_official_rfm(self):
        purchases = self.review.purchases
        grouped = purchases.groupby("CustomerID").agg(
            Last=("InvoiceDate", "max"),
            Frequency=("InvoiceNo", "nunique"),
            Monetary=("TotalPrice", "sum"),
        )
        reference = pd.Timestamp(self.window[1]) + pd.Timedelta(days=1)
        recency = (reference - grouped["Last"].dt.normalize()).dt.days
        official = self.customers.set_index("CustomerID").loc[grouped.index]

        self.assertTrue((recency == official["Recency"]).all())
        self.assertTrue((grouped["Frequency"] == official["Frequency"]).all())
        self.assertTrue(
            np.allclose(grouped["Monetary"], official["Monetary"])
        )

    def test_history_belongs_to_the_selected_customer_only(self):
        profile = self.profile("12346")

        for frame in [profile.purchases, profile.negatives, profile.pairs]:
            self.assertEqual(set(frame["CustomerID"]), {"12346"})

        expected = reference_totals(
            "returns_cancellations.csv", "2010-12-01", "2011-12-09"
        )
        self.assertLess(len(profile.negatives), expected["rows"])

    def test_unknown_customer_is_rejected(self):
        with self.assertRaises(KeyError):
            self.profile("00000")

    def test_exceptional_cases_raise_a_review_warning(self):
        for customer_id, value, segment in [
            ("16446", "168,469.60", "High-Value Loyal Customers"),
            ("12346", "77,183.60", "Established Repeat Customers"),
        ]:
            with self.subTest(customer_id):
                profile = self.profile(customer_id)
                level, message = review_notice(profile)

                self.assertEqual(level, "warning")
                self.assertIn(value, message)
                self.assertIn("Do not treat this customer as verified", message)
                # Nothing is reassigned or reduced.
                self.assertEqual(profile.record["Segment"], segment)
                self.assertAlmostEqual(
                    profile.gross_value, profile.record["Monetary"], 2
                )

    def test_review_candidates_are_ordered_by_flagged_value(self):
        table = review_candidates(self.customers, self.review.pairs)

        self.assertEqual(list(table["CustomerID"].head(2)), ["16446", "12346"])
        self.assertTrue(table["FlaggedValue"].is_monotonic_decreasing)

    def test_likely_ambiguous_and_unmatched_stay_distinct(self):
        sale = ("1", "A", 5, "2011-01-01", 2.0, "1", "France")
        cases = {
            # one large sale with two possible cancellations
            "info": (
                [("1", "A", 600, "2011-01-01", 2.0, "1", "France")],
                [("C2", "A", -600, "2011-01-02", 2.0, "1", "France"),
                 ("C3", "A", -600, "2011-01-03", 2.0, "1", "France")],
            ),
            # small likely match
            "note": (
                [sale], [("C2", "A", -5, "2011-01-02", 2.0, "1", "France")]
            ),
            # unmatched negative line
            None: (
                [sale], [("C2", "B", -5, "2011-01-02", 2.0, "1", "France")]
            ),
        }
        customers = pd.DataFrame({
            "CustomerID": ["1"], "Segment": [SEGMENTS[0]],
        })

        for level, (sales, credits) in cases.items():
            with self.subTest(level):
                review = review_cancellations(lines(sales), lines(credits))
                profile = build_profile(
                    "1", customers, review,
                    product_catalog(review.purchases, review.negatives),
                    self.window,
                )
                notice = review_notice(profile)

                self.assertEqual(notice and notice[0], level)

                if level == "info":
                    self.assertIn("ambiguous", notice[1])
                    self.assertEqual(profile.likely_value, 0)
                    self.assertGreater(profile.ambiguous_value, 0)
                    self.assertEqual(
                        set(profile.purchases[REVIEW_COLUMN]), {AMBIGUOUS}
                    )
                if level == "note":
                    self.assertEqual(
                        set(profile.purchases[REVIEW_COLUMN]), {LIKELY}
                    )

    def test_profile_export(self):
        export = profile_export(self.profile("16446"))
        values = defaultdict(str, zip(export["Field"], export["Value"]))

        self.assertEqual(values["CustomerID"], "16446")
        self.assertEqual(values["Segment"], "High-Value Loyal Customers")
        self.assertEqual(values["Recency_FullPeriodDays"], 1)
        self.assertEqual(values["Frequency_FullPeriodInvoices"], 2)
        self.assertAlmostEqual(values["GrossPurchaseValueGBP"], 168472.5)
        self.assertAlmostEqual(
            values["PurchaseValueWithLikelyCancellationGBP"], 168469.6
        )
        self.assertIn("Review before use", values["CancellationReviewNote"])
        # No ambiguous names that could be read as 180-day model inputs.
        self.assertFalse(
            {"Recency", "Frequency", "Monetary"} & set(export["Field"])
        )
        self.assertIn(b"Field,Value", to_csv_bytes(export))

    def test_segment_overview_keeps_official_values(self):
        official = load_segments()
        overview = segment_overview(
            official, self.customers, self.review.pairs
        )

        self.assertEqual(list(overview["Segment"]), SEGMENTS)
        merged = overview.set_index("Segment")["Total_Monetary"]
        self.assertTrue(
            merged.equals(
                official.set_index("Segment")["Total_Monetary"].loc[SEGMENTS]
            )
        )
        self.assertAlmostEqual(
            overview["LikelyCancelledValue"].sum(),
            self.review.pairs["Value"].sum(), 2,
        )
        self.assertTrue(
            (overview["LikelyCancelledValue"]
             <= overview["Total_Monetary"]).all()
        )


if __name__ == "__main__":
    unittest.main()

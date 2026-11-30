"""Data-quality reconciliation and cleaning-stage counts."""

import unittest

from services.cancellation_service import AMBIGUOUS, LIKELY, NO_MATCH
from services.data_service import (
    load_excluded_transactions,
    load_final_cleaning_summary,
    load_missing_values,
    load_reviewed_transactions,
    load_table,
)
from services.quality_service import (
    NegativeFilters,
    cleaning_stages,
    excluded_summary,
    field_table,
    filter_negatives,
    negative_facts,
    overlap_facts,
    quality_issues,
    reconciliation,
    status_by_side,
    threshold_context,
)
from tests.helpers import raw_rows


class QualityData(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.report = load_table("data_quality_report.csv")
        cls.cleaning = load_table("cleaning_summary.csv")
        cls.final = load_final_cleaning_summary()
        cls.review = load_reviewed_transactions()
        cls.excluded = load_excluded_transactions()


class CleaningStages(QualityData):

    def test_stages_chain_from_raw_records_to_eligible_purchases(self):
        stages = cleaning_stages(self.cleaning, self.final)

        self.assertEqual(stages["Before"].iloc[0], 541909)
        self.assertEqual(stages["Remaining"].iloc[-1], 391153)
        self.assertTrue(
            (stages["Before"] - stages["Removed"] == stages["Remaining"]).all()
        )
        self.assertTrue(
            (stages["Before"].iloc[1:].to_numpy()
             == stages["Remaining"].iloc[:-1].to_numpy()).all()
        )
        # Sequential counts are exclusive, so they add up.
        self.assertEqual(stages["Removed"].sum(), 541909 - 391153)
        self.assertEqual(
            list(stages["Removed"]), [5268, 135037, 40, 0, 8506, 1905]
        )
        self.assertEqual(
            list(stages["Kind"].str.split().str[0]),
            ["Removed"] * 4 + ["Set"] * 2,
        )

    def test_reconciliation_passes_on_the_real_files(self):
        checks = reconciliation(
            self.cleaning, self.final, self.review.purchases,
            self.review.negatives, self.excluded,
        )
        self.assertEqual(len(checks), 17)
        self.assertTrue(checks["Passed"].all(), checks[~checks["Passed"]])

    def test_reconciliation_detects_a_mismatch(self):
        checks = reconciliation(
            self.cleaning, self.final, self.review.purchases.iloc[:-1],
            self.review.negatives, self.excluded,
        ).set_index("Check")

        self.assertFalse(
            checks.loc["Purchase lines in cleaned_purchases.csv", "Passed"]
        )
        self.assertFalse(
            checks.loc["Purchases + returns + non-merchandise = preprocessed",
                       "Passed"]
        )
        self.assertTrue(checks.loc["Countries", "Passed"])


class QualityIssues(QualityData):

    def test_initial_issues_exclude_the_total_row(self):
        issues = quality_issues(self.report)
        self.assertNotIn("Total records", set(issues["Quality Issue"]))
        self.assertEqual(len(issues), 8)
        counts = issues.set_index("Quality Issue")["Count"]
        self.assertEqual(counts["Missing CustomerID"], 135080)
        self.assertEqual(counts["Duplicate records"], 5268)

    def test_overlap_between_initial_counts_and_removals(self):
        facts = overlap_facts(self.report, self.cleaning)
        self.assertEqual(facts["duplicates_without_id"], 135080 - 135037)
        self.assertEqual(facts["price_raw"], 2 + 2515)
        self.assertEqual(facts["price_removed"], 40)
        self.assertEqual(facts["price_removed_earlier"], 2477)

    def test_field_table(self):
        table = field_table(load_missing_values()).set_index("Field")
        self.assertEqual(len(table), 8)
        self.assertEqual(table.loc["CustomerID", "Missing_Count"], 135080)
        self.assertEqual(table.loc["Description", "Missing_Count"], 1454)
        self.assertEqual(table.loc["Quantity", "Missing_Count"], 0)
        self.assertIn("pounds sterling", table.loc["UnitPrice", "Definition"])
        self.assertTrue(table["Definition"].str.len().gt(10).all())


class Exclusions(QualityData):

    def test_excluded_summary_matches_an_independent_count(self):
        summary = excluded_summary(self.excluded)
        rows = raw_rows("excluded_transactions.csv")

        self.assertEqual(summary["Lines"].sum(), 1905)
        directions = summary.groupby("Direction")["Lines"].sum()
        self.assertEqual(
            directions["Negative line"],
            sum(int(r["Quantity"]) < 0 for r in rows),
        )
        self.assertEqual(directions["Purchase line"], 1539)
        self.assertEqual(directions["Negative line"], 366)
        self.assertAlmostEqual(
            summary["Value"].sum(),
            sum(float(r["TotalPrice"]) for r in rows), 6,
        )
        self.assertEqual(
            set(summary["StockCode"]),
            {"POST", "M", "C2", "DOT", "BANK CHARGES", "D", "CRUK"},
        )


class NegativeLines(QualityData):

    def test_negative_facts(self):
        facts = negative_facts(self.review.negatives)
        self.assertEqual(facts["lines"], 8506)
        self.assertEqual(facts["cancellation_prefix"], 8506)
        self.assertEqual(facts["negative_quantity"], 8506)
        self.assertAlmostEqual(facts["value"], 471750.71, 2)
        self.assertEqual(facts["invoices"], 3383)
        self.assertEqual(facts["customers"], 1534)

    def test_status_counts_do_not_overlap(self):
        table = status_by_side(
            self.review.purchases, self.review.negatives
        ).set_index("Status")

        self.assertEqual(table["NegativeLines"].sum(), 8506)
        self.assertEqual(table["PurchaseLines"].sum(), 391153)
        self.assertAlmostEqual(table["NegativeValue"].sum(), 471750.71, 2)
        self.assertEqual(table.loc[LIKELY, "NegativeLines"], 2120)
        self.assertEqual(
            table.loc[LIKELY, "NegativeLines"],
            table.loc[LIKELY, "PurchaseLines"],
        )
        self.assertAlmostEqual(
            table.loc[LIKELY, "NegativeValue"],
            table.loc[LIKELY, "PurchaseValue"], 4,
        )
        self.assertEqual(table.loc[AMBIGUOUS, "NegativeLines"], 634)
        self.assertEqual(table.loc[NO_MATCH, "NegativeLines"], 5752)

    def test_threshold_context(self):
        purchases, pairs = self.review.purchases, self.review.pairs
        default = threshold_context(purchases, pairs, 1000)

        self.assertEqual(default["likely_lines"], 16)
        self.assertAlmostEqual(default["likely_value"], 281348.56, 2)
        self.assertEqual(default["likely_customers"], 10)
        self.assertGreater(default["share_below"], 99.9)

        values = [
            threshold_context(purchases, pairs, t)["likely_lines"]
            for t in [100, 500, 1000, 5000, 100000]
        ]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(values[-1], 1)  # only customer 16446's line

    def test_negative_filters_match_an_independent_selection(self):
        negatives = self.review.negatives
        rows = raw_rows("returns_cancellations.csv")

        selected = filter_negatives(
            negatives, NegativeFilters(id_query="123", min_value=50.0)
        )
        expected = [
            r for r in rows
            if "123" in r["CustomerID"] and -float(r["TotalPrice"]) >= 50
        ]
        self.assertEqual(len(selected), len(expected))

        likely = filter_negatives(negatives, NegativeFilters(statuses=(LIKELY,)))
        self.assertEqual(len(likely), 2120)

        invoice = filter_negatives(
            negatives, NegativeFilters(invoice_query="C581484")
        )
        self.assertEqual(set(invoice["CustomerID"]), {"16446"})

        self.assertEqual(len(filter_negatives(negatives, NegativeFilters())),
                         8506)
        self.assertTrue(
            filter_negatives(negatives, NegativeFilters(id_query="none")).empty
        )


if __name__ == "__main__":
    unittest.main()

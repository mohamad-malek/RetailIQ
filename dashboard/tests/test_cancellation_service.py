"""Cancellation-review rules, on constructed cases and on the real exports."""

import unittest
from collections import defaultdict

from services.cancellation_service import (
    AMBIGUOUS,
    LIKELY,
    NO_MATCH,
    REVIEW_COLUMN,
    exceptional_pairs,
    review_cancellations,
    status_breakdown,
)
from services.data_service import load_purchases, load_returns
from tests.helpers import lines


def sale(invoice, time, quantity=5, code="A", price=2.0, customer="1"):

    return (invoice, code, quantity, time, price, customer, "France")


def credit(invoice, time, quantity=5, code="A", price=2.0, customer="1"):

    return (invoice, code, -quantity, time, price, customer, "France")


def review(sales, credits):

    return review_cancellations(lines(sales), lines(credits))


def statuses(result):

    return (
        list(result.purchases[REVIEW_COLUMN]),
        list(result.negatives[REVIEW_COLUMN]),
    )


class MatchingRules(unittest.TestCase):

    def test_unique_pair_is_a_likely_match(self):
        result = review(
            [sale("1", "2011-01-01 10:00")],
            [credit("C2", "2011-01-04 09:00")],
        )

        self.assertEqual(statuses(result), ([LIKELY], [LIKELY]))
        self.assertEqual(len(result.pairs), 1)
        pair = result.pairs.iloc[0]
        self.assertEqual(pair["PurchaseInvoice"], "1")
        self.assertEqual(pair["CancellationInvoice"], "C2")
        self.assertEqual(pair["LagDays"], 3)
        self.assertEqual(pair["Value"], 10.0)

    def test_two_possible_purchases_are_ambiguous(self):
        result = review(
            [sale("1", "2011-01-01"), sale("2", "2011-01-02")],
            [credit("C3", "2011-01-03")],
        )

        self.assertEqual(
            statuses(result), ([AMBIGUOUS, AMBIGUOUS], [AMBIGUOUS])
        )
        self.assertTrue(result.pairs.empty)

    def test_one_purchase_is_never_matched_twice(self):
        result = review(
            [sale("1", "2011-01-01")],
            [credit("C2", "2011-01-02"), credit("C3", "2011-01-03")],
        )

        self.assertEqual(
            statuses(result), ([AMBIGUOUS], [AMBIGUOUS, AMBIGUOUS])
        )
        self.assertTrue(result.pairs.empty)

    def test_interleaved_history_stays_conservative(self):
        result = review(
            [sale("1", "2011-01-01"), sale("3", "2011-01-03")],
            [credit("C2", "2011-01-02"), credit("C4", "2011-01-04")],
        )

        self.assertTrue(result.pairs.empty)
        self.assertEqual(set(result.negatives[REVIEW_COLUMN]), {AMBIGUOUS})

    def test_purchase_after_the_negative_line_cannot_match(self):
        result = review(
            [sale("2", "2011-01-05")], [credit("C1", "2011-01-01")]
        )

        self.assertEqual(statuses(result), ([NO_MATCH], [NO_MATCH]))

    def test_same_timestamp_is_allowed(self):
        result = review(
            [sale("1", "2011-01-01 10:00")],
            [credit("C2", "2011-01-01 10:00")],
        )

        self.assertEqual(statuses(result), ([LIKELY], [LIKELY]))

    def test_every_key_must_be_identical(self):
        differences = {
            "customer": dict(customer="2"),
            "product": dict(code="B"),
            "price": dict(price=2.01),
            "quantity": dict(quantity=4),
        }

        for name, change in differences.items():
            with self.subTest(name):
                result = review(
                    [sale("1", "2011-01-01")],
                    [credit("C2", "2011-01-02", **change)],
                )
                self.assertEqual(statuses(result), ([NO_MATCH], [NO_MATCH]))

    def test_inputs_and_totals_are_unchanged(self):
        sales = lines([sale("1", "2011-01-01")])
        credits = lines([credit("C2", "2011-01-02")])
        before = (sales.copy(), credits.copy())

        result = review_cancellations(sales, credits)

        self.assertTrue(sales.equals(before[0]))
        self.assertTrue(credits.equals(before[1]))
        self.assertEqual(
            result.purchases["TotalPrice"].sum(), sales["TotalPrice"].sum()
        )

    def test_exceptional_threshold_and_breakdown(self):
        result = review(
            [sale("1", "2011-01-01", quantity=600),
             sale("2", "2011-01-01", quantity=2, code="B")],
            [credit("C3", "2011-01-02", quantity=600),
             credit("C4", "2011-01-02", quantity=2, code="B"),
             credit("C5", "2011-01-02", code="Z")],
        )

        flagged = exceptional_pairs(result.pairs, result.purchases)
        self.assertEqual(list(flagged["PurchaseInvoice"]), ["1"])

        breakdown = status_breakdown(result.negatives).set_index("Status")
        self.assertEqual(breakdown.loc[LIKELY, "Lines"], 2)
        self.assertEqual(breakdown.loc[AMBIGUOUS, "Lines"], 0)
        self.assertEqual(breakdown.loc[NO_MATCH, "AbsoluteValue"], 10.0)


class RealData(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.purchases = load_purchases()
        cls.negatives = load_returns()
        cls.result = review_cancellations(cls.purchases, cls.negatives)

    def test_known_exceptional_cancellations_are_found(self):
        pairs = self.result.pairs.set_index("PurchaseInvoice")

        self.assertEqual(pairs.loc["581483", "CancellationInvoice"], "C581484")
        self.assertAlmostEqual(pairs.loc["581483", "Value"], 168469.60, 2)
        self.assertEqual(pairs.loc["541431", "CancellationInvoice"], "C541433")
        self.assertAlmostEqual(pairs.loc["541431", "Value"], 77183.60, 2)

    def test_matching_is_one_to_one_and_respects_the_criteria(self):
        pairs = self.result.pairs
        likely_sales = (self.result.purchases[REVIEW_COLUMN] == LIKELY).sum()
        likely_credits = (self.result.negatives[REVIEW_COLUMN] == LIKELY).sum()

        self.assertTrue(pairs.index.is_unique)
        self.assertEqual(likely_sales, len(pairs))
        self.assertEqual(likely_credits, len(pairs))
        self.assertTrue(
            (pairs["PurchaseDate"] <= pairs["CancellationDate"]).all()
        )

    def test_agrees_with_an_independent_brute_force_implementation(self):
        sales = defaultdict(list)

        for row in self.purchases.itertuples():
            key = (row.CustomerID, row.StockCode, round(row.UnitPrice, 4),
                   row.Quantity)
            sales[key].append((row.InvoiceDate, row.Index))

        candidates = {}
        uses = defaultdict(int)

        for row in self.negatives.itertuples():
            key = (row.CustomerID, row.StockCode, round(row.UnitPrice, 4),
                   -row.Quantity)
            found = [
                index for time, index in sales.get(key, [])
                if time <= row.InvoiceDate
            ]
            candidates[row.Index] = found

            for index in found:
                uses[index] += 1

        expected = {
            found[0] for found in candidates.values()
            if len(found) == 1 and uses[found[0]] == 1
        }

        self.assertEqual(set(self.result.pairs.index), expected)

    def test_official_totals_are_preserved(self):
        self.assertEqual(len(self.result.purchases), len(self.purchases))
        self.assertAlmostEqual(
            self.result.purchases["TotalPrice"].sum(), 8737227.64, 2
        )


if __name__ == "__main__":
    unittest.main()

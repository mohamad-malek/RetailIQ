"""Filtering, KPIs, aggregations, insights and CSV content."""

import io
import unittest
from datetime import date

import pandas as pd

from services.data_service import (
    load_business_kpis,
    load_observation_window,
    load_reviewed_transactions,
    load_table,
)
from services.export_service import export_filename, to_csv_bytes
from services.insights_service import market_concentration, purchase_insights
from services.purchase_service import (
    PurchaseFilters,
    apply_filters,
    market_performance,
    month_coverage,
    monthly_negative,
    monthly_trend,
    product_catalog,
    product_performance,
    summarize_kpis,
)
from tests.helpers import lines, reference_totals


WINDOW = (date(2010, 12, 1), date(2011, 12, 9))
FULL = PurchaseFilters(*WINDOW)

SAMPLE = lines([
    ("1", "A", 2, "2011-01-01 00:00", 5.0, "c1", "France"),
    ("1", "B", 1, "2011-01-01 00:00", 3.0, "c1", "France"),
    ("2", "A", 4, "2011-01-31 23:59", 5.0, "c2", "Spain"),
    ("3", "B", 7, "2011-03-15 12:00", 3.0, "c1", "France"),
])


class Filtering(unittest.TestCase):

    def select(self, **kwargs):
        defaults = dict(start=date(2011, 1, 1), end=date(2011, 12, 9))
        defaults.update(kwargs)

        return apply_filters(SAMPLE, PurchaseFilters(**defaults))

    def test_date_range_includes_both_end_days_completely(self):
        selected = self.select(end=date(2011, 1, 31))
        self.assertEqual(list(selected["InvoiceNo"]), ["1", "1", "2"])

    def test_country_product_and_combined_filters(self):
        self.assertEqual(len(self.select(countries=("Spain",))), 1)
        self.assertEqual(len(self.select(products=("B",))), 2)

        combined = self.select(
            countries=("France",), products=("B",), end=date(2011, 2, 1)
        )
        self.assertEqual(list(combined["TotalPrice"]), [3.0])

    def test_empty_selection_has_no_invented_values(self):
        empty = self.select(countries=("Japan",))
        kpis = summarize_kpis(empty, empty)

        self.assertEqual(kpis["gross_value"], 0.0)
        self.assertEqual(kpis["invoices"], 0)
        self.assertIsNone(kpis["value_per_invoice"])
        self.assertEqual(kpis["negative_value"], 0.0)
        self.assertTrue(market_performance(empty).empty)
        self.assertTrue(
            product_performance(empty, product_catalog(SAMPLE, empty)).empty
        )
        self.assertEqual(
            purchase_insights(empty, None, None, None, None, None), []
        )

    def test_product_filter_counts_only_selected_lines(self):
        kpis = summarize_kpis(self.select(products=("B",)), SAMPLE.iloc[0:0])

        self.assertEqual(kpis["gross_value"], 24.0)
        self.assertEqual(kpis["invoices"], 2)
        self.assertEqual(kpis["value_per_invoice"], 12.0)


class MonthlySeries(unittest.TestCase):

    def test_missing_months_are_zero_and_boundaries_are_partial(self):
        monthly = monthly_trend(
            apply_filters(
                SAMPLE, PurchaseFilters(date(2011, 1, 1), date(2011, 3, 20))
            ),
            date(2011, 1, 1), date(2011, 3, 20), WINDOW,
        )

        self.assertEqual(
            list(monthly["Month"]), ["2011-01", "2011-02", "2011-03"]
        )
        self.assertEqual(list(monthly["GrossValue"]), [33.0, 0.0, 21.0])
        self.assertEqual(list(monthly["Invoices"]), [2, 0, 1])
        self.assertEqual(list(monthly["Partial"]), [False, False, True])
        self.assertEqual(monthly["DaysCovered"].iloc[2], 20)

    def test_end_of_data_makes_december_2011_partial(self):
        coverage = month_coverage(
            ["2010-12", "2011-12"], *WINDOW, WINDOW
        ).set_index("Month")

        self.assertFalse(coverage.loc["2010-12", "Partial"])
        self.assertTrue(coverage.loc["2011-12", "Partial"])
        self.assertEqual(coverage.loc["2011-12", "DaysCovered"], 9)

    def test_negative_values_are_reported_as_absolute(self):
        credits = lines(
            [("C1", "A", -2, "2011-02-02", 5.0, "c1", "France")]
        )
        monthly = monthly_negative(
            credits, date(2011, 1, 1), date(2011, 2, 28), WINDOW
        )

        self.assertEqual(list(monthly["AbsoluteValue"]), [0.0, 10.0])
        self.assertEqual(list(monthly["Lines"]), [0, 1])


class AgainstOfficialExports(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.review = load_reviewed_transactions()
        cls.purchases = cls.review.purchases
        cls.negatives = cls.review.negatives
        cls.catalog = product_catalog(cls.purchases, cls.negatives)
        cls.window = load_observation_window()

    def test_unfiltered_kpis_equal_business_kpis(self):
        official = load_business_kpis()
        kpis = summarize_kpis(
            apply_filters(self.purchases, FULL),
            apply_filters(self.negatives, FULL),
        )

        self.assertEqual(self.window, WINDOW)
        expected = {
            "gross_value": "Gross Purchase Value (GBP)",
            "invoices": "Total Purchase Orders",
            "customers": "Total Customers",
            "value_per_invoice": "Average Order Value (GBP)",
            "units": "Total Units Purchased",
            "negative_value": "Absolute Negative-Line Value (GBP)",
        }

        for key, name in expected.items():
            with self.subTest(name):
                self.assertAlmostEqual(kpis[key], official[name], delta=0.006)

    def test_monthly_series_equal_monthly_exports(self):
        monthly = monthly_trend(self.purchases, *WINDOW, WINDOW)
        official = load_table("monthly_sales.csv").sort_values("Month")

        for ours, theirs in [("GrossValue", "Sales"), ("Invoices", "Orders"),
                             ("Customers", "Customers"), ("Units", "Units")]:
            with self.subTest(theirs):
                for a, b in zip(monthly[ours], official[theirs]):
                    self.assertAlmostEqual(a, b, delta=0.006)

        negative = monthly_negative(self.negatives, *WINDOW, WINDOW)
        returns = load_table("monthly_returns.csv").sort_values("Month")

        for a, b in zip(negative["AbsoluteValue"], returns["ReturnValue"]):
            self.assertAlmostEqual(a, b, delta=0.006)

    def test_market_and_product_tables_equal_exports(self):
        cases = [
            (market_performance(self.purchases), "country_sales.csv",
             "Country"),
            (product_performance(self.purchases, self.catalog),
             "product_sales.csv", "StockCode"),
        ]

        for table, filename, key in cases:
            with self.subTest(filename):
                official = pd.read_csv(
                    load_table.__globals__["TABLES_PATH"] / filename,
                    dtype={key: str},
                ).set_index(key)
                ours = table.set_index(key).loc[official.index]

                self.assertEqual(len(table), len(official))
                self.assertLess(
                    (ours["GrossValue"] - official["Sales"]).abs().max(), 0.006
                )
                self.assertTrue((ours["Invoices"] == official["Orders"]).all())

                if "Description" in official:
                    self.assertTrue(
                        (ours["Description"] == official["Description"]).all()
                    )

    def test_filtered_results_match_an_independent_calculation(self):
        cases = {
            "date": dict(start="2011-03-01", end="2011-03-31"),
            "country": dict(countries=("France",)),
            "product": dict(products=("22423",)),
            "combined": dict(
                start="2011-09-05", end="2011-11-17",
                countries=("Germany", "EIRE"), products=("22423", "POST"),
            ),
            "no match": dict(countries=("Japan",), products=("22423",),
                             start="2010-12-01", end="2010-12-02"),
        }

        for name, case in cases.items():
            with self.subTest(name):
                case = {
                    "start": "2010-12-01", "end": "2011-12-09",
                    "countries": (), "products": (), **case,
                }
                filters = PurchaseFilters(
                    date.fromisoformat(case["start"]),
                    date.fromisoformat(case["end"]),
                    case["countries"], case["products"],
                )
                purchases = apply_filters(self.purchases, filters)
                negatives = apply_filters(self.negatives, filters)
                kpis = summarize_kpis(purchases, negatives)

                sales = reference_totals("cleaned_purchases.csv", **case)
                credits = reference_totals("returns_cancellations.csv", **case)

                self.assertEqual(len(purchases), sales["rows"])
                self.assertEqual(len(negatives), credits["rows"])
                self.assertAlmostEqual(
                    kpis["gross_value"], sales["value"], delta=0.001
                )
                self.assertEqual(kpis["invoices"], sales["invoices"])
                self.assertEqual(kpis["customers"], sales["customers"])
                self.assertEqual(kpis["units"], sales["units"])
                self.assertAlmostEqual(
                    kpis["negative_value"], -credits["value"], delta=0.001
                )

    def test_insights_state_the_cancellation_of_the_leading_product(self):
        markets = market_performance(self.purchases)
        insights = purchase_insights(
            self.purchases,
            monthly_trend(self.purchases, *WINDOW, WINDOW),
            markets,
            product_performance(self.purchases, self.catalog),
            self.review.pairs,
            self.catalog,
        )
        text = {item.title: item.text for item in insights}

        self.assertIn("United Kingdom", text["Leading market"])
        self.assertIn("November 2011", text["Peak purchase period"])
        self.assertIn("likely matching cancellation", text["Leading product"])
        self.assertIn("C581484", text["Largest purchase line"])
        self.assertIn(
            "cannot be compared",
            market_concentration(markets.head(1)).text,
        )


class Exports(unittest.TestCase):

    def read(self, table):
        return pd.read_csv(
            io.BytesIO(to_csv_bytes(table)),
            dtype={"StockCode": str, "InvoiceNo": str, "CustomerID": str},
        )

    def test_records_round_trip(self):
        filtered = apply_filters(
            SAMPLE,
            PurchaseFilters(date(2011, 1, 1), date(2011, 12, 9), ("Spain",)),
        )
        exported = self.read(filtered)

        self.assertEqual(list(exported.columns), list(filtered.columns))
        self.assertEqual(list(exported["InvoiceNo"]), ["2"])
        self.assertEqual(exported["TotalPrice"].sum(), 20.0)

    def test_value_columns_are_named_as_gross_purchase_value(self):
        exported = self.read(market_performance(SAMPLE))

        self.assertIn("GrossPurchaseValueGBP", exported.columns)
        self.assertNotIn("Revenue", " ".join(exported.columns))

    def test_empty_export_keeps_its_header(self):
        exported = self.read(SAMPLE.iloc[0:0])

        self.assertEqual(len(exported), 0)
        self.assertIn("TotalPrice", exported.columns)

    def test_file_name_records_the_selection(self):
        self.assertEqual(
            export_filename("x", FULL), "retailiq_x_20101201-20111209.csv"
        )
        self.assertTrue(
            export_filename(
                "x", PurchaseFilters(*WINDOW, ("France",))
            ).endswith("_filtered.csv")
        )


if __name__ == "__main__":
    unittest.main()

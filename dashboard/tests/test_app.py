"""Page-level tests with Streamlit AppTest."""

import base64
import io
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import plotly.io as pio
import streamlit as st
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash

from services import data_service
from tests.helpers import APP_PATH, reference_totals
from views import purchase_analytics


FIRST, LAST = date(2010, 12, 1), date(2011, 12, 9)


def money(value):

    return f"£{value:,.2f}"


def numbers(values):
    """Decode a numeric array as Plotly serialises it (plain or base64)."""

    if isinstance(values, dict):
        data = base64.b64decode(values["bdata"])
        return np.frombuffer(data, dtype=values["dtype"])

    return np.asarray(values)


class DashboardTest(unittest.TestCase):

    def open_app(self, page=None):
        at = AppTest.from_file(str(APP_PATH), default_timeout=120).run()

        if page:
            self.go_to(at, page)

        return at

    def go_to(self, at, page):
        # AppTest.switch_page() only accepts file-based pages. These pages are
        # callables registered with a url_path, so select them by its hash.
        at._page_hash = calc_hash(page)
        at.run()

    def assert_healthy(self, at):
        self.assertEqual([e.value for e in at.exception], [])
        self.assertEqual([e.value for e in at.error], [])

    def metrics(self, at):
        """KPI values by label; the first occurrence wins."""

        values = {}

        for metric in at.metric:
            values.setdefault(metric.label, metric.value)

        return values


class ExecutiveOverview(DashboardTest):

    def test_official_figures_and_disclosures(self):
        at = self.open_app()
        self.assert_healthy(at)

        self.assertEqual(at.title[0].value, "Executive Overview")
        values = self.metrics(at)
        self.assertEqual(values["Gross Purchase Value"], "£8.74M")
        self.assertEqual(values["Purchasing Customers"], "4,334")
        self.assertEqual(values["Purchase Invoices"], "18,402")
        self.assertEqual(values["Average Order Value"], "£474.80")
        self.assertEqual(values["Test MAE"], "£623.41")
        self.assertEqual(len(at.get("plotly_chart")), 3)

        text = " ".join(m.value for m in at.markdown)

        for phrase in [
            "01 December 2010", "09 December 2011", "135,037",
            "December 2011 is incomplete", "not net revenue or profit",
            "not reduced by subsequent", "likely matching cancellation",
            "not proven outcomes",
        ]:
            with self.subTest(phrase):
                self.assertIn(phrase, " ".join(text.split()))

    def test_missing_export_shows_a_message_instead_of_crashing(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)

        with mock.patch.object(
            data_service, "TABLES_PATH", Path("/nonexistent/tables")
        ):
            at = self.open_app()

        self.assertEqual(len(at.exception), 0)
        self.assertIn("monthly", at.error[0].value)


class Navigation(DashboardTest):

    def test_every_page_in_the_menu_renders(self):
        pages = {
            "": "Executive Overview",
            "purchases": "Purchase Analytics",
            "customers": "Customer Intelligence",
            "predictions": "Predictive Intelligence",
            "marketing": "Marketing Strategy",
            "evaluation": "Model Evaluation",
            "data-quality": "Data Quality Center",
            "methodology": "About & Methodology",
        }
        at = self.open_app()

        for url_path, title in pages.items():
            with self.subTest(title):
                self.go_to(at, url_path)
                self.assert_healthy(at)
                self.assertEqual(at.title[0].value, title)


class PurchaseAnalyticsErrors(DashboardTest):

    def test_unexpected_transaction_schema_shows_a_message(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)

        for name in ["cleaned_purchases.csv", "returns_cancellations.csv"]:
            Path(folder.name, name).write_text(
                "InvoiceNo,InvoiceDate\n1,2011-01-01\n", encoding="utf-8"
            )

        with mock.patch.object(
            data_service, "PROCESSED_PATH", Path(folder.name)
        ):
            at = self.open_app("purchases")

        self.assertEqual(len(at.exception), 0)
        self.assertIn("missing expected column", at.error[0].value)
        self.assertEqual(len(at.metric), 0)


class PurchaseAnalytics(DashboardTest):

    def setUp(self):
        self.exports = {}
        original = purchase_analytics.render_exports

        def capture(filters, exports):
            self.exports = {stem: table for _, stem, table in exports}
            original(filters, exports)

        patcher = mock.patch.object(
            purchase_analytics, "render_exports", capture
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def check_selection(self, at, start=FIRST, end=LAST, countries=(),
                        products=()):
        """KPIs and every export must equal an independent calculation."""

        self.assert_healthy(at)

        arguments = dict(
            start=start.isoformat(), end=end.isoformat(),
            countries=countries, products=products,
        )
        sales = reference_totals("cleaned_purchases.csv", **arguments)
        credits = reference_totals("returns_cancellations.csv", **arguments)
        values = self.metrics(at)

        self.assertEqual(
            values["Gross Purchase Value"], money(sales["value"])
        )
        self.assertEqual(values["Purchase Invoices"], f"{sales['invoices']:,}")
        self.assertEqual(
            values["Purchasing Customers"], f"{sales['customers']:,}"
        )
        self.assertEqual(values["Units Purchased"], f"{sales['units']:,}")
        self.assertEqual(
            values["Absolute Negative Value"], money(-credits["value"])
        )

        label = (
            "Selected-Line Value per Invoice"
            if products else "Average Value per Invoice"
        )
        self.assertEqual(
            values[label], money(sales["value"] / sales["invoices"])
        )

        self.assertEqual(len(self.exports["purchase_records"]), sales["rows"])
        self.assertEqual(
            len(self.exports["negative_records"]), credits["rows"]
        )

        for stem, column in [
            ("product_performance", "GrossValue"),
            ("market_performance", "GrossValue"),
            ("monthly_trends", "GrossValue"),
            ("purchase_records", "TotalPrice"),
        ]:
            self.assertAlmostEqual(
                self.exports[stem][column].sum(), sales["value"], delta=0.001
            )

        self.assertEqual(len(at.get("download_button")), 5)

    def set_dates(self, at, *dates):
        at.date_input(key="pa_dates_0").set_value(tuple(dates)).run()

    def test_default_selection(self):
        at = self.open_app("purchases")

        self.assertEqual(at.title[0].value, "Purchase Analytics")
        self.assertTrue(at.button(key="pa_reset").disabled)
        self.check_selection(at)
        self.assertEqual(len(at.get("plotly_chart")), 4)

    def test_date_filter(self):
        at = self.open_app("purchases")
        start, end = date(2011, 3, 1), date(2011, 3, 31)
        self.set_dates(at, start, end)

        self.check_selection(at, start, end)
        self.assertEqual(
            list(self.exports["monthly_trends"]["Month"]), ["2011-03"]
        )

    def test_country_filter(self):
        at = self.open_app("purchases")
        at.multiselect(key="pa_countries_0").set_value(["France"]).run()

        self.check_selection(at, countries=("France",))
        self.assertEqual(
            list(self.exports["market_performance"]["Country"]), ["France"]
        )

    def test_product_filter_changes_the_invoice_value_label(self):
        at = self.open_app("purchases")
        at.multiselect(key="pa_products_0").set_value(["22423"]).run()

        self.check_selection(at, products=("22423",))
        self.assertTrue(any(
            "not complete invoice totals" in " ".join(c.value.split())
            for c in at.caption
        ))

    def test_combined_filters_and_reset(self):
        at = self.open_app("purchases")
        start, end = date(2011, 9, 5), date(2011, 11, 17)
        self.set_dates(at, start, end)
        at.multiselect(key="pa_countries_0").set_value(["Germany", "EIRE"])
        at.multiselect(key="pa_products_0").set_value(["22423"]).run()

        self.check_selection(
            at, start, end, ("Germany", "EIRE"), ("22423",)
        )

        at.button(key="pa_reset").click().run()

        self.assertEqual(at.date_input(key="pa_dates_1").value, (FIRST, LAST))
        self.assertEqual(at.multiselect(key="pa_countries_1").value, [])
        self.assertEqual(at.multiselect(key="pa_products_1").value, [])
        self.check_selection(at)

    def test_selection_without_any_records(self):
        at = self.open_app("purchases")
        self.set_dates(at, FIRST, date(2010, 12, 2))
        at.multiselect(key="pa_countries_0").set_value(["Japan"]).run()

        self.assert_healthy(at)
        self.assertEqual(len(at.metric), 0)
        self.assertIn("No purchases or negative transactions",
                      at.info[0].value)
        self.assertFalse(at.button(key="pa_reset").disabled)

    def test_selection_with_only_negative_lines(self):
        # StockCodes that never occur in the purchase data.
        negatives = data_service.load_returns()
        purchases = data_service.load_purchases()
        only_negative = sorted(
            set(negatives["StockCode"]) - set(purchases["StockCode"])
        )

        at = self.open_app("purchases")
        at.multiselect(key="pa_products_0").set_value(only_negative[:1]).run()

        self.assert_healthy(at)
        values = self.metrics(at)
        self.assertEqual(values["Gross Purchase Value"], "£0.00")
        self.assertEqual(values["Selected-Line Value per Invoice"], "—")
        self.assertNotEqual(values["Absolute Negative Value"], "£0.00")
        self.assertEqual(len(self.exports["purchase_records"]), 0)
        self.assertGreater(len(self.exports["negative_records"]), 0)

    def test_download_buttons_deliver_the_filtered_rows(self):
        # Capture what each button would generate when clicked.
        buttons = {}

        def record(container, label, data=None, **kwargs):
            buttons[kwargs["key"]] = (data, kwargs["file_name"])
            return False

        with mock.patch.object(DeltaGenerator, "download_button", record):
            at = self.open_app("purchases")
            at.multiselect(key="pa_countries_0").set_value(["France"]).run()

        self.assert_healthy(at)
        self.assertEqual(len(buttons), 5)

        files = {}
        for key, (generate, file_name) in buttons.items():
            self.assertTrue(file_name.endswith("_filtered.csv"))
            files[key.removeprefix("pa_export_")] = pd.read_csv(
                io.BytesIO(generate()),
                dtype={"InvoiceNo": str, "StockCode": str, "CustomerID": str},
            )

        arguments = dict(
            start=FIRST.isoformat(), end=LAST.isoformat(),
            countries=("France",),
        )
        sales = reference_totals("cleaned_purchases.csv", **arguments)
        credits = reference_totals("returns_cancellations.csv", **arguments)

        records = files["purchase_records"]
        self.assertEqual(len(records), sales["rows"])
        self.assertEqual(set(records["Country"]), {"France"})
        self.assertAlmostEqual(records["TotalPrice"].sum(), sales["value"], 2)
        self.assertIn("CancellationReview", records)

        self.assertEqual(len(files["negative_records"]), credits["rows"])
        self.assertEqual(set(files["negative_records"]["Country"]), {"France"})

        markets = files["market_performance"]
        self.assertEqual(list(markets["Country"]), ["France"])
        self.assertAlmostEqual(
            markets["GrossPurchaseValueGBP"].sum(), sales["value"], 2
        )

        for name in ["product_performance", "monthly_trends"]:
            self.assertAlmostEqual(
                files[name]["GrossPurchaseValueGBP"].sum(), sales["value"], 1
            )

    def test_chart_data_matches_the_selection(self):
        at = self.open_app("purchases")
        at.multiselect(key="pa_countries_0").set_value(["France"]).run()
        self.assert_healthy(at)

        sales = reference_totals(
            "cleaned_purchases.csv",
            start=FIRST.isoformat(), end=LAST.isoformat(),
            countries=("France",),
        )
        figures = [
            pio.from_json(chart.proto.spec) for chart in at.get("plotly_chart")
        ]
        monthly = figures[0].data[0]

        self.assertEqual(len(monthly.x), 13)
        self.assertEqual((monthly.x[0], monthly.x[-1]),
                         ("Dec 2010", "Dec 2011"))
        self.assertAlmostEqual(numbers(monthly.y).sum(), sales["value"], 2)
        self.assertEqual(list(monthly.marker.pattern.shape), [""] * 12 + ["/"])

    def test_incomplete_date_range_asks_for_the_end_date(self):
        at = self.open_app("purchases")
        self.set_dates(at, date(2011, 3, 1))

        self.assert_healthy(at)
        self.assertIn("Select an end date", at.info[0].value)
        self.assertEqual(len(at.metric), 0)

    def test_trend_and_ranking_selectors(self):
        at = self.open_app("purchases")

        for metric in ["Purchase invoices", "Purchasing customers",
                       "Units purchased", "Gross purchase value"]:
            with self.subTest(metric):
                at.segmented_control(key="pa_trend_metric").set_value(
                    metric
                ).run()
                self.assert_healthy(at)

        for ranking in ["Quantity", "Invoice count", "Gross value"]:
            with self.subTest(ranking):
                at.segmented_control(key="pa_product_ranking").set_value(
                    ranking
                ).run()
                self.assert_healthy(at)

    def test_navigation_between_pages_keeps_filters(self):
        at = self.open_app("purchases")
        at.multiselect(key="pa_countries_0").set_value(["France"]).run()

        self.go_to(at, "")  # the default page has an empty url_path
        self.assert_healthy(at)
        self.assertEqual(at.title[0].value, "Executive Overview")

        self.go_to(at, "purchases")
        self.assertEqual(at.title[0].value, "Purchase Analytics")
        self.assertEqual(
            at.multiselect(key="pa_countries_0").value, ["France"]
        )
        self.check_selection(at, countries=("France",))


if __name__ == "__main__":
    unittest.main()

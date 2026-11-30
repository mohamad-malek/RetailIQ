"""Small builders and an independent reference calculation for the tests."""

import csv
from functools import lru_cache
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_PATH = PROJECT_ROOT / "data" / "processed"
TABLES_PATH = PROJECT_ROOT / "outputs" / "tables"
APP_PATH = PROJECT_ROOT / "dashboard" / "app.py"


def lines(rows):
    """Transaction frame from (invoice, code, quantity, time, price, customer,
    country) tuples."""

    frame = pd.DataFrame(
        rows,
        columns=[
            "InvoiceNo", "StockCode", "Quantity", "InvoiceDate", "UnitPrice",
            "CustomerID", "Country",
        ],
    )
    frame["InvoiceDate"] = pd.to_datetime(frame["InvoiceDate"])
    frame["Description"] = "ITEM " + frame["StockCode"]
    frame["TotalPrice"] = frame["Quantity"] * frame["UnitPrice"]

    return frame


@lru_cache(maxsize=None)
def raw_rows(filename):

    with open(PROCESSED_PATH / filename, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def reference_totals(filename, start, end, countries=(), products=()):
    """Filtered totals computed with the csv module only, without pandas.

    start and end are ISO date strings, both inclusive.
    """

    selected = [
        row for row in raw_rows(filename)
        if start <= row["InvoiceDate"][:10] <= end
        and (not countries or row["Country"] in countries)
        and (not products or row["StockCode"] in products)
    ]

    return {
        "rows": len(selected),
        "value": sum(float(row["TotalPrice"]) for row in selected),
        "invoices": len({row["InvoiceNo"] for row in selected}),
        "customers": len({row["CustomerID"] for row in selected}),
        "units": sum(int(row["Quantity"]) for row in selected),
    }

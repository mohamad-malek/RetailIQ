"""CSV exports for the current Purchase Analytics selection."""

# Money and price values keep up to four decimals: some unit prices in the
# source data are below one penny.

DECIMALS = 4

EXPORT_HEADERS = {
    "GrossValue": "GrossPurchaseValueGBP",
    "SharePct": "SharePercent",
    "LikelyCancelledValue": "LikelyCancelledValueGBP",
}


def to_csv_bytes(table):

    # Only decimal columns are rounded; dates and identifiers stay as they are.
    decimals = dict.fromkeys(table.select_dtypes("float").columns, DECIMALS)

    return (
        table.round(decimals)
        .rename(columns=EXPORT_HEADERS)
        .to_csv(index=False)
        .encode("utf-8")
    )


def export_filename(name, filters):
    """File name that records the date range and whether lists were filtered."""

    suffix = "_filtered" if filters.countries or filters.products else ""

    return (
        f"retailiq_{name}_{filters.start:%Y%m%d}-{filters.end:%Y%m%d}"
        f"{suffix}.csv"
    )

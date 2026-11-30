"""Data Quality Center: raw-data issues, cleaning pipeline, cancellation review."""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from components.layout import key_findings, page_header, show_data_error
from components.metrics import format_count, format_currency
from services.cancellation_service import (
    LIKELY,
    REVIEW_COLUMN,
    CancellationReview,
)
from services.data_service import (
    DataError,
    load_excluded_transactions,
    load_final_cleaning_summary,
    load_missing_values,
    load_observation_window,
    load_reviewed_transactions,
    load_table,
)
from views import quality_cleaning, quality_dataset, quality_review


@dataclass
class QualityData:

    report: pd.DataFrame        # data_quality_report.csv (raw file)
    missing: pd.DataFrame       # missing_values.csv (raw file)
    cleaning: pd.DataFrame      # cleaning_summary.csv (sequential steps)
    final: pd.Series            # final_cleaning_summary.csv
    excluded: pd.DataFrame      # excluded_transactions.csv
    monthly_returns: pd.DataFrame
    review: CancellationReview
    window: tuple


def load_quality_data():

    return QualityData(
        report=load_table("data_quality_report.csv"),
        missing=load_missing_values(),
        cleaning=load_table("cleaning_summary.csv"),
        final=load_final_cleaning_summary(),
        excluded=load_excluded_transactions(),
        monthly_returns=load_table("monthly_returns.csv"),
        review=load_reviewed_transactions(),
        window=load_observation_window(),
    )


def render_key_findings(data):

    final = data.final
    raw = final["Original transaction records"]
    eligible = final["Final purchase records"]
    issues = data.report.set_index("Quality Issue")["Percentage"]
    negatives = data.review.negatives
    likely = int((negatives[REVIEW_COLUMN] == LIKELY).sum())

    key_findings("Key Findings", [
        f"**{format_count(eligible)} of {format_count(raw)} raw records "
        f"({eligible / raw * 100:.1f}%) are eligible purchase lines** after "
        "cleaning and separation.",
        f"**Missing CustomerID is the largest issue** "
        f"({issues['Missing CustomerID']:.2f}% of raw records), so results "
        "cover identified customers only.",
        f"**{format_count(len(negatives))} negative lines "
        f"({format_currency(final['Absolute negative-line value (GBP)'])}) "
        "are kept separately** and not subtracted: values are gross, not net "
        "revenue.",
        f"**{format_count(likely)} negative lines have a likely match** to a "
        "purchase. Likely matches are inferred, not confirmed cancellations.",
    ], icon=":material/summarize:")


def render():

    page_header(
        "RESEARCH & VALIDATION",
        "Data Quality Center",
        "What was wrong with the raw data, how it was cleaned, and how "
        "returns and cancellations were reviewed.",
    )

    try:
        data = load_quality_data()
    except DataError as error:
        show_data_error(error)
        return

    st.caption(
        ":material/database: Figures from the original cleaning exports of "
        "notebook 01. The cleaning pipeline is not re-run here and no file is "
        "changed."
    )

    render_key_findings(data)

    dataset_tab, cleaning_tab, review_tab = st.tabs([
        ":material/dataset: Dataset & Quality Issues",
        ":material/cleaning_services: Cleaning Pipeline",
        ":material/assignment_return: Returns & Cancellation Review",
    ])

    with dataset_tab:
        quality_dataset.render(data)

    with cleaning_tab:
        quality_cleaning.render(data)

    with review_tab:
        quality_review.render(data)

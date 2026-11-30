"""Cached, schema-validated access to the exported analytical files.

The dashboard only reads exports produced by the notebooks. Every loader checks
that the file exists, has the expected columns and is not empty, and raises
``DataError`` with a readable message otherwise.
"""

from pathlib import Path

import joblib
import pandas as pd
import streamlit as st

from services.cancellation_service import CancellationReview, review_cancellations


# Project directories

PROJECT_ROOT = Path(__file__).resolve().parents[2]

PROCESSED_PATH = PROJECT_ROOT / "data" / "processed"
TABLES_PATH = PROJECT_ROOT / "outputs" / "tables"
FIGURES_PATH = PROJECT_ROOT / "outputs" / "figures"
MODELS_PATH = PROJECT_ROOT / "models"

# Supplementary cancellation sensitivity analysis (notebook 06). These are
# experimental results, kept apart from the official exports above.
SENSITIVITY_PATH = PROJECT_ROOT / "outputs" / "sensitivity"


class DataError(Exception):
    """An analytical export is missing, unreadable, malformed or empty."""


# Expected columns per file: "text", "number" or "date".

TRANSACTION_SCHEMA = {
    "InvoiceNo": "text",
    "StockCode": "text",
    "Description": "text",
    "Quantity": "number",
    "InvoiceDate": "date",
    "UnitPrice": "number",
    "CustomerID": "text",
    "Country": "text",
    "TotalPrice": "number",
}

SCHEMAS = {
    "cleaned_purchases.csv": TRANSACTION_SCHEMA,
    "returns_cancellations.csv": TRANSACTION_SCHEMA,
    "segmented_customers.csv": {
        "CustomerID": "text",
        "Recency": "number",
        "Frequency": "number",
        "Monetary": "number",
        "Cluster": "number",
        "Segment": "text",
        "Marketing_Action": "text",
        "Marketing_Objective": "text",
        "Retention_Priority": "text",
        "PCA1": "number",
        "PCA2": "number",
    },
    # Prediction exports: Recency, Frequency and Monetary here describe a
    # 180-day window, not the full period used for segmentation.
    "prediction_train.csv": {
        "CustomerID": "text",
        "Recency": "number",
        "Frequency": "number",
        "Monetary": "number",
        "FuturePurchaseValue": "number",
    },
    "test_predictions.csv": {
        "CustomerID": "text",
        "Recency": "number",
        "Frequency": "number",
        "Monetary": "number",
        "FuturePurchaseValue": "number",
        "Predicted_Baseline": "number",
        "Predicted_Linear": "number",
        "Predicted_RF": "number",
    },
    "business_kpis.csv": {"Metric": "text", "Value": "number"},
    "cleaning_summary.csv": {
        "Step": "text",
        "Before": "number",
        "Removed": "number",
        "Remaining": "number",
    },
    "monthly_sales.csv": {
        "Month": "text",
        "Sales": "number",
        "Orders": "number",
        "Customers": "number",
        "Units": "number",
    },
    "segment_summary.csv": {
        "Cluster": "number",
        "Segment": "text",
        "Customers": "number",
        "Recency_Median": "number",
        "Frequency_Median": "number",
        "Monetary_Median": "number",
        "Total_Monetary": "number",
        "Customer_Share": "number",
        "Monetary_Share": "number",
        "Retention_Priority": "text",
        "Marketing_Objective": "text",
        "Marketing_Action": "text",
    },
    "model_comparison.csv": {
        "Model": "text",
        "MAE": "number",
        "RMSE": "number",
        "R2": "number",
    },
    "prediction_sensitivity.csv": {
        "Model": "text",
        "Customers": "number",
        "MAE": "number",
        "RMSE": "number",
        "R2": "number",
    },
    # Clustering evaluation (notebook 04)
    "cluster_evaluation.csv": {
        "K": "number",
        "Inertia": "number",
        "Silhouette": "number",
        "Davies_Bouldin": "number",
        "Smallest_Cluster": "number",
    },
    "cluster_stability.csv": {
        "K": "number",
        "Initialization_ARI_Mean": "number",
        "Initialization_ARI_Std": "number",
        "Subsampling_ARI_Mean": "number",
        "Subsampling_ARI_Std": "number",
        "Subsampling_ARI_Min": "number",
    },
    "candidate_cluster_profiles.csv": {
        "K": "number",
        "Cluster": "number",
        "Customers": "number",
        "Recency_Median": "number",
        "Frequency_Median": "number",
        "Monetary_Median": "number",
        "Customer_Share": "number",
        "Monetary_Share": "number",
    },
    "cluster_sensitivity.csv": {
        "Excluded_Customers": "number",
        "Remaining_Customers": "number",
        "Adjusted_Rand_Index": "number",
    },
    # Hypothesis tests (notebook 05)
    "rfm_hypothesis_results.csv": {
        "Hypothesis": "text",
        "Feature": "text",
        "Expected_Direction": "text",
        "Spearman_Rho": "number",
        "P_Value": "number",
        "Sample_Size": "number",
        "Adjusted_P_Value": "number",
        "Decision": "text",
        "Conclusion": "text",
    },
    "model_hypothesis_results.csv": {
        "Hypothesis": "text",
        "Linear_MAE": "number",
        "Random_Forest_MAE": "number",
        "Mean_Error_Difference": "number",
        "CI_Lower_95": "number",
        "CI_Upper_95": "number",
        "P_Value": "number",
        "Bootstrap_Iterations": "number",
        "Decision": "text",
        "Conclusion": "text",
    },
    # Data quality and cleaning (notebooks 01 and 02)
    "data_quality_report.csv": {
        "Quality Issue": "text",
        "Count": "number",
        "Percentage": "number",
    },
    "missing_values.csv": {
        "Missing_Count": "number",
        "Missing_Percentage": "number",
    },
    "final_cleaning_summary.csv": {"Metric": "text", "Value": "number"},
    "monthly_returns.csv": {
        "Month": "text",
        "ReturnRecords": "number",
        "ReturnValue": "number",
    },
    "excluded_transactions.csv": TRANSACTION_SCHEMA,
    # Supplementary cancellation sensitivity analysis (notebook 06)
    "scenario_summary.csv": {
        "Scenario": "text",
        "Description": "text",
        "ExcludedLines": "number",
        "ExcludedGrossValueGBP": "number",
        "ExcludedShareOfGrossPct": "number",
        "CustomersAffected": "number",
    },
    "segmentation_comparison.csv": {
        "Scenario": "text",
        "CommonCustomers": "number",
        "AdjustedRandIndex": "number",
        "SameSegmentPct": "number",
        "ChangedSegmentCustomers": "number",
        "ChangedSegmentWithUnchangedRFM": "number",
    },
    "predictive_model_comparison.csv": {
        "Scenario": "text",
        "Evaluation": "text",
        "Models": "text",
        "Features": "text",
        "Target": "text",
        "Model": "text",
        "Customers": "number",
        "MAE": "number",
    },
    "hypothesis_comparison.csv": {
        "Scenario": "text",
        "Hypothesis": "text",
        "P_Value": "number",
        "Decision": "text",
    },
}

# Identifiers must stay text so that codes such as "85123A" are preserved.

TEXT_DTYPES = {"CustomerID": str, "InvoiceNo": str, "StockCode": str}

# Free-text columns that may legitimately contain blanks.

NULLABLE_COLUMNS = {"Description"}

REQUIRED_KPIS = [
    "Gross Purchase Value (GBP)",
    "Total Customers",
    "Total Purchase Orders",
    "Average Order Value (GBP)",
]


def validate_frame(frame, filename, schema):
    """Raise ``DataError`` if ``frame`` does not satisfy ``schema``."""

    missing = [column for column in schema if column not in frame.columns]

    if missing:
        raise DataError(
            f"{filename} is missing expected column(s): {', '.join(missing)}."
        )

    if frame.empty:
        raise DataError(f"{filename} contains no data rows.")

    for column, kind in schema.items():
        series = frame[column]

        if kind == "number" and not pd.api.types.is_numeric_dtype(series):
            raise DataError(f"{filename}: column '{column}' must be numeric.")

        if kind == "date" and not pd.api.types.is_datetime64_any_dtype(series):
            raise DataError(f"{filename}: column '{column}' must contain dates.")

        if column not in NULLABLE_COLUMNS and series.isna().any():
            raise DataError(f"{filename}: column '{column}' has empty values.")


# Cached data loading
# ``modified_time`` is part of the cache key, so re-exported files are reloaded.


@st.cache_data
def read_csv(path, modified_time, parse_dates=None):

    return pd.read_csv(path, parse_dates=parse_dates, dtype=TEXT_DTYPES)


def _modified_time(path):

    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        raise DataError(
            f"Required data file is missing: {path.parent.name}/{path.name}"
        ) from None


def _load(directory, filename, parse_dates=None):

    path = directory / filename
    modified_time = _modified_time(path)

    try:
        frame = read_csv(str(path), modified_time, parse_dates)
    except (ValueError, OSError) as error:
        # Covers empty files, parser errors and missing date columns.
        raise DataError(f"{filename} could not be read: {error}") from error

    validate_frame(frame, filename, SCHEMAS.get(filename, {}))

    return frame


def load_table(filename):

    return _load(TABLES_PATH, filename)


def load_sensitivity_table(filename):
    """Supplementary result of notebook 06, not an official export."""

    return _load(SENSITIVITY_PATH, filename)


def load_processed(filename, parse_dates=None):

    return _load(PROCESSED_PATH, filename, parse_dates)


def load_purchases():

    return load_processed("cleaned_purchases.csv", parse_dates=["InvoiceDate"])


def load_returns():

    return load_processed(
        "returns_cancellations.csv", parse_dates=["InvoiceDate"]
    )


def load_customers():

    return load_processed("segmented_customers.csv")


def load_segments():

    return load_table("segment_summary.csv")


def load_predictions():

    return load_processed("test_predictions.csv")


def load_training_data():

    return load_processed("prediction_train.csv")


@st.cache_data
def _pca_variance(path, modified_time):

    # Trusted project artifact written by notebook 04; only read, never refitted.
    return [float(v) for v in joblib.load(path)["pca"].explained_variance_ratio_]


def load_pca_explained_variance():
    """Variance share of the two plotted components, or ``None`` if unreadable.

    Only used for axis labels, so a problem here must not block the page.
    """

    path = MODELS_PATH / "kmeans_model.joblib"

    try:
        return _pca_variance(str(path), path.stat().st_mtime_ns)
    except Exception:  # unpickling can fail in many different ways
        return None


SEGMENTATION_KEYS = {
    "model", "scaler", "pca", "features", "transformation", "segment_names",
    "reference_date",
}


@st.cache_resource
def _segmentation_artifact(path, modified_time):

    # Trusted project artifact written by notebook 04; only read, never refitted.
    return joblib.load(path)


def load_segmentation_artifact():
    """The saved K-Means bundle (model, scaler, PCA and settings).

    Read-only: the dashboard never refits or overwrites it.
    """

    path = MODELS_PATH / "kmeans_model.joblib"
    modified_time = _modified_time(path)

    try:
        content = _segmentation_artifact(str(path), modified_time)
    except Exception as error:  # unpickling can fail in many different ways
        raise DataError(
            f"kmeans_model.joblib could not be loaded: {error}"
        ) from error

    if not isinstance(content, dict) or not SEGMENTATION_KEYS <= set(content):
        raise DataError(
            "kmeans_model.joblib does not have the expected structure."
        )

    return content


def load_model_results():

    return load_table("model_comparison.csv")


def load_final_cleaning_summary():
    """final_cleaning_summary.csv as a Series indexed by metric name."""

    return load_table("final_cleaning_summary.csv").set_index("Metric")["Value"]


def load_missing_values():

    # Written with the column names as an unnamed index (notebook 01).
    table = load_table("missing_values.csv")

    return table.rename(columns={table.columns[0]: "Field"})


def load_excluded_transactions():

    return load_processed(
        "excluded_transactions.csv", parse_dates=["InvoiceDate"]
    )


def load_business_kpis():

    data = load_table("business_kpis.csv").set_index("Metric")["Value"]

    missing = [name for name in REQUIRED_KPIS if name not in data.index]

    if missing:
        raise DataError(
            f"business_kpis.csv is missing metric(s): {', '.join(missing)}."
        )

    return data


@st.cache_data
def _date_range(path, modified_time):

    dates = pd.read_csv(
        path, usecols=["InvoiceDate"], parse_dates=["InvoiceDate"]
    )["InvoiceDate"]

    return dates.min().date(), dates.max().date()


def load_observation_window():
    """First and last purchase dates of the cleaned purchase data."""

    path = PROCESSED_PATH / "cleaned_purchases.csv"
    modified_time = _modified_time(path)

    try:
        return _date_range(str(path), modified_time)
    except (ValueError, OSError, AttributeError) as error:
        raise DataError(f"{path.name} could not be read: {error}") from error


@st.cache_data
def _reviewed(purchases_mtime, returns_mtime):

    return review_cancellations(load_purchases(), load_returns())


def load_reviewed_transactions() -> CancellationReview:
    """Purchases and negative lines annotated with cancellation-review status.

    Matching runs on the complete datasets, so page filters never change the
    status of a line. Intended for reuse by later customer-level modules.
    """

    return _reviewed(
        _modified_time(PROCESSED_PATH / "cleaned_purchases.csv"),
        _modified_time(PROCESSED_PATH / "returns_cancellations.csv"),
    )

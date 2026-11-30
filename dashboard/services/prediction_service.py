"""Loading and using the trained purchase-value models.

The models come from notebook 05 and are only used for inference. Nothing is
refitted.

Inputs are Recency, Frequency and Monetary of the **180 days before a cutoff
date**; the output estimates gross purchase value in the **following 90 days**.
These features differ from the full-period RFM used for segmentation.

``joblib.load`` executes code stored in the file, so only the artifact inside
this project's ``models`` folder is ever loaded.
"""

from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd
import streamlit as st
from scipy.spatial import cKDTree

from services import data_service
from services.data_service import DataError
from services.filtering import contains_text, within


MODEL_FILE = "purchase_prediction_models.joblib"

FEATURES = ["Recency", "Frequency", "Monetary"]
TARGET = "FuturePurchaseValue"
LOOKBACK_DAYS = 180
FORECAST_DAYS = 90

# model name in the artifact -> column in test_predictions.csv
MODEL_COLUMNS = {
    "Median Baseline": "Predicted_Baseline",
    "Multiple Linear Regression": "Predicted_Linear",
    "Random Forest": "Predicted_RF",
}

# Lowest test MAE in model_comparison.csv; tests verify that it still is.
DEFAULT_MODEL = "Multiple Linear Regression"

REPRODUCTION_TOLERANCE = 0.01  # GBP


class ModelError(DataError):
    """The model artifact is missing, malformed or behaves unexpectedly."""


@dataclass(frozen=True)
class PredictionArtifact:

    models: dict
    features: list
    lookback_days: int
    forecast_days: int
    training_cutoff: pd.Timestamp
    testing_cutoff: pd.Timestamp
    clip_negative: bool


# Loading and validation


def validate_artifact(content):
    """Turn the loaded object into a ``PredictionArtifact`` or raise."""

    if not isinstance(content, dict):
        raise ModelError("The model file does not contain the expected bundle.")

    required = [
        "models", "features", "target", "lookback_days", "forecast_days",
        "training_cutoff", "testing_cutoff", "clip_negative_predictions",
    ]
    missing = [key for key in required if key not in content]

    if missing:
        raise ModelError(f"The model file is missing: {', '.join(missing)}.")

    # The order matters: it is the column order the models were fitted with.
    if list(content["features"]) != FEATURES:
        raise ModelError(
            f"Unexpected model features or order: {content['features']}."
        )

    if content["target"] != TARGET:
        raise ModelError(f"Unexpected model target: {content['target']}.")

    if (content["lookback_days"], content["forecast_days"]) != (
        LOOKBACK_DAYS, FORECAST_DAYS
    ):
        raise ModelError(
            "The models do not use a 180-day history and 90-day horizon."
        )

    models = content["models"]

    if set(models) != set(MODEL_COLUMNS):
        raise ModelError(f"Unexpected set of models: {', '.join(models)}.")

    for name, model in models.items():
        if not callable(getattr(model, "predict", None)):
            raise ModelError(f"{name} cannot make predictions.")

        fitted = getattr(model, "feature_names_in_", None)

        if fitted is not None and list(fitted) != FEATURES:
            raise ModelError(f"{name} was fitted with different features.")

    return PredictionArtifact(
        models=models,
        features=list(content["features"]),
        lookback_days=int(content["lookback_days"]),
        forecast_days=int(content["forecast_days"]),
        training_cutoff=pd.Timestamp(content["training_cutoff"]),
        testing_cutoff=pd.Timestamp(content["testing_cutoff"]),
        clip_negative=bool(content["clip_negative_predictions"]),
    )


def verify_reproduction(artifact, test_predictions):
    """Confirm the loaded models still produce the exported predictions."""

    clipped, _ = predict(artifact, test_predictions)

    for name, column in MODEL_COLUMNS.items():
        difference = np.abs(
            clipped[name].to_numpy() - test_predictions[column].to_numpy()
        ).max()

        if not difference <= REPRODUCTION_TOLERANCE:
            raise ModelError(
                f"{name} does not reproduce the exported test predictions "
                f"(largest difference £{difference:,.2f}). Check that the "
                "model file and scikit-learn version are unchanged."
            )


@st.cache_resource(show_spinner="Loading prediction models…")
def _load_verified(path, model_mtime, predictions_mtime):

    try:
        content = joblib.load(path)
    except Exception as error:  # unpickling can fail in many different ways
        raise ModelError(f"{MODEL_FILE} could not be loaded: {error}") from error

    artifact = validate_artifact(content)
    verify_reproduction(artifact, data_service.load_predictions())

    return artifact


def load_artifact():
    """The validated project artifact, cached until a source file changes."""

    model_path = data_service.MODELS_PATH / MODEL_FILE
    predictions_path = data_service.PROCESSED_PATH / "test_predictions.csv"

    for path in (model_path, predictions_path):
        if not path.is_file():
            raise ModelError(
                f"Required file is missing: {path.parent.name}/{path.name}"
            )

    return _load_verified(
        str(model_path),
        model_path.stat().st_mtime_ns,
        predictions_path.stat().st_mtime_ns,
    )


# Inference


def input_errors(recency, frequency, monetary, lookback=LOOKBACK_DAYS):
    """Reasons why a feature combination cannot exist in a 180-day window."""

    errors = []

    def whole(value):
        return value is not None and float(value).is_integer()

    if not whole(recency) or not 1 <= recency <= lookback:
        errors.append(
            f"Recency must be a whole number of days from 1 to {lookback}."
        )

    if not whole(frequency) or frequency < 1:
        errors.append(
            "Frequency must be a whole number of invoices, at least 1."
        )

    if monetary is None or not np.isfinite(monetary) or monetary <= 0:
        errors.append("Monetary value must be greater than £0.")

    return errors


def predict(artifact, inputs):
    """Run every model.

    inputs: DataFrame containing the three 180-day features. Extra columns are
    ignored and columns are put into the fitted order.

    Returns (predictions, raw): ``predictions`` applies the artifact's clipping
    at zero, ``raw`` is the unmodified model output.

    Rows that cannot describe a 180-day window are rejected, which also stops
    full-period segmentation data (recency up to 374 days) being used by
    mistake.
    """

    missing = [name for name in artifact.features if name not in inputs]

    if missing:
        raise ValueError(f"Missing model input(s): {', '.join(missing)}.")

    features = inputs[artifact.features]

    if features.empty or features.isna().any().any():
        raise ValueError("Model inputs are empty or incomplete.")

    invalid = (
        (features["Recency"] < 1)
        | (features["Recency"] > artifact.lookback_days)
        | (features["Frequency"] < 1)
        | (features["Monetary"] <= 0)
    )

    if invalid.any():
        raise ValueError(
            f"{int(invalid.sum())} row(s) are not valid "
            f"{artifact.lookback_days}-day features."
        )

    raw = pd.DataFrame(
        {name: artifact.models[name].predict(features)
         for name in MODEL_COLUMNS},
        index=inputs.index,
    )

    predictions = raw.clip(lower=0) if artifact.clip_negative else raw.copy()

    return predictions, raw


def single_input(recency, frequency, monetary):

    return pd.DataFrame(
        [[recency, frequency, monetary]], columns=FEATURES
    )


# Training reference used to judge simulator inputs


class TrainingReference:
    """Ranges and density of the training features.

    "Unusual combination" is measured as distance to the nearest training
    customer in standardised log space. The threshold is the 99th percentile of
    that distance among training customers themselves.
    """

    def __init__(self, training):

        features = training[FEATURES]

        self.size = len(features)
        self.minimum = features.min()
        self.maximum = features.max()
        self.median = features.median()

        per_invoice = features["Monetary"] / features["Frequency"]
        self.invoice_value_low = float(per_invoice.quantile(0.01))
        self.invoice_value_high = float(per_invoice.quantile(0.99))

        logged = np.log1p(features.to_numpy(dtype=float))
        self._mean = logged.mean(axis=0)
        self._std = logged.std(axis=0)

        points = (logged - self._mean) / self._std
        self._tree = cKDTree(points)

        # k=2: the closest point of every training row is the row itself.
        distances, _ = self._tree.query(points, k=2)
        self.neighbor_threshold = float(np.quantile(distances[:, 1], 0.99))

    def nearest_distance(self, recency, frequency, monetary):

        point = np.log1p(np.array([recency, frequency, monetary], dtype=float))
        distance, _ = self._tree.query((point - self._mean) / self._std)

        return float(distance)


def input_warnings(recency, frequency, monetary, reference,
                   lookback=LOOKBACK_DAYS):
    """Plausibility warnings for inputs that are logically valid."""

    warnings = []
    values = dict(zip(FEATURES, (recency, frequency, monetary)))
    formats = {"Recency": "{:,.0f}", "Frequency": "{:,.0f}",
               "Monetary": "£{:,.2f}"}

    outside = False

    for name, value in values.items():
        low, high = reference.minimum[name], reference.maximum[name]

        if not low <= value <= high:
            outside = True
            text = formats[name]
            warnings.append(
                f"{name} {text.format(value)} is outside the training range "
                f"{text.format(low)} to {text.format(high)}."
            )

    if outside:
        warnings.append(
            "Outside the training range the estimates are extrapolations: "
            "Random Forest cannot go beyond what it saw, and Linear Regression "
            "continues in a straight line."
        )

    per_invoice = monetary / frequency

    if not (reference.invoice_value_low
            <= per_invoice <= reference.invoice_value_high):
        warnings.append(
            f"Average value per invoice (£{per_invoice:,.2f}) is unusual. 98% "
            f"of training customers were between "
            f"£{reference.invoice_value_low:,.2f} and "
            f"£{reference.invoice_value_high:,.2f}."
        )

    # Recency r means the latest purchase was r days before the cutoff, so
    # every invoice falls on one of (lookback - r + 1) days.
    days_available = lookback - int(recency) + 1

    if frequency > days_available:
        warnings.append(
            f"{frequency:,.0f} invoices with a recency of {recency:,.0f} days "
            f"leaves only {days_available} possible purchase day(s), so "
            "several invoices would be needed on the same day."
        )

    if reference.nearest_distance(recency, frequency, monetary) > (
        reference.neighbor_threshold
    ):
        warnings.append(
            "Few or no training customers resemble this combination of values."
        )

    return warnings


# Example scenarios


@dataclass(frozen=True)
class Scenario:

    name: str
    description: str
    recency: int
    frequency: int
    monetary: float


def example_scenarios(training):
    """Real training rows that are central to recognisable groups.

    For each group the row closest to the group's median (in standardised log
    space) is used, so every example is a combination that actually occurred.
    """

    data = training[FEATURES]
    quantile = data.quantile

    recent = data["Recency"] <= quantile(0.25)["Recency"]
    lapsing = data["Recency"] >= quantile(0.75)["Recency"]
    once = data["Frequency"] == 1
    repeat = data["Frequency"] >= quantile(0.75)["Frequency"]
    top = (
        (data["Frequency"] >= quantile(0.95)["Frequency"])
        & (data["Monetary"] >= quantile(0.95)["Monetary"])
    )

    groups = [
        ("Typical customer", "Central to the whole training group",
         pd.Series(True, index=data.index)),
        ("Recent repeat buyer", "Recency in the lowest quarter, frequent",
         recent & repeat),
        ("Recent single purchase", "Recency in the lowest quarter, one invoice",
         recent & once),
        ("Lapsing single purchase",
         "Recency in the highest quarter, one invoice", lapsing & once),
        ("High-value frequent buyer",
         "Frequency and value in the top 5%", top),
    ]

    logged = np.log1p(data.astype(float))
    scaled = (logged - logged.mean()) / logged.std()

    scenarios = []

    for name, description, members in groups:
        if not members.any():
            continue

        distance = ((scaled[members] - scaled[members].median()) ** 2).sum(axis=1)
        row = data.loc[distance.sort_values(kind="stable").index[0]]

        scenarios.append(Scenario(
            name, description, int(row["Recency"]), int(row["Frequency"]),
            round(float(row["Monetary"]), 2),
        ))

    return scenarios


# Historical test results


def evaluation_windows(artifact):
    """Date boundaries of the two cohorts. "End" dates are exclusive."""

    rows = []

    for cohort, cutoff in [
        ("Training", artifact.training_cutoff),
        ("Testing", artifact.testing_cutoff),
    ]:
        rows.append({
            "Cohort": cohort,
            "HistoryStart": cutoff - pd.Timedelta(days=artifact.lookback_days),
            "Cutoff": cutoff,
            "TargetEnd": cutoff + pd.Timedelta(days=artifact.forecast_days),
        })

    return pd.DataFrame(rows)


def error_summary(test_predictions):
    """Spread of individual errors per model, from the exported predictions."""

    rows = []

    for name, column in MODEL_COLUMNS.items():
        error = test_predictions[column] - test_predictions[TARGET]

        rows.append({
            "Model": name,
            "MeanAbsoluteError": float(error.abs().mean()),
            "MedianAbsoluteError": float(error.abs().median()),
            "P90AbsoluteError": float(error.abs().quantile(0.9)),
            "MaxAbsoluteError": float(error.abs().max()),
            "OverPredictedPct": float((error > 0).mean() * 100),
            "UnderPredictedPct": float((error < 0).mean() * 100),
        })

    return pd.DataFrame(rows)


def percentile_rank(training, feature, value):
    """Percentage of training customers at or below ``value``."""

    return float((training[feature] <= value).mean() * 100)


def cohort_facts(training, test):
    """Facts about the two cohorts that limit how results can be read."""

    return {
        "train_customers": len(training),
        "test_customers": len(test),
        "shared_customers": int(
            training["CustomerID"].isin(test["CustomerID"]).sum()
        ),
        "train_zero_pct": float((training[TARGET] == 0).mean() * 100),
        "test_zero_pct": float((test[TARGET] == 0).mean() * 100),
        "train_mean_target": float(training[TARGET].mean()),
        "test_mean_target": float(test[TARGET].mean()),
    }


def historical_record(customer_id, test_predictions):
    """Stored test-period row of a customer, or ``None``."""

    row = test_predictions[test_predictions["CustomerID"] == customer_id]

    return None if row.empty else row.iloc[0]


@dataclass(frozen=True)
class HistoryFilters:
    """Filters for the historical test customers."""

    id_query: str = ""
    outcome: str = "All"
    recency: tuple = (None, None)
    frequency: tuple = (None, None)
    monetary: tuple = (None, None)


OUTCOMES = ["All", "Purchased again", "No purchase"]


def history_table(test_predictions, model, filters):
    """Filtered historical test rows with the error of the selected model."""

    data = test_predictions
    mask = (
        contains_text(data["CustomerID"], filters.id_query)
        & within(data["Recency"], filters.recency)
        & within(data["Frequency"], filters.frequency)
        & within(data["Monetary"], filters.monetary)
    )

    if filters.outcome == "Purchased again":
        mask &= data[TARGET] > 0
    elif filters.outcome == "No purchase":
        mask &= data[TARGET] == 0

    selected = data[mask]
    error = selected[MODEL_COLUMNS[model]] - selected[TARGET]

    return selected.assign(Error=error, AbsoluteError=error.abs())

"""Customer Intelligence: segmentation, explorer and Customer 360."""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from components.layout import page_header, show_data_error
from services.cancellation_service import CancellationReview
from services.customer_service import validate_customers
from services.data_service import (
    DataError,
    load_customers,
    load_observation_window,
    load_pca_explained_variance,
    load_predictions,
    load_reviewed_transactions,
    load_segments,
)
from services.prediction_service import evaluation_windows, load_artifact
from services.purchase_service import product_catalog
from views import customer_360, customer_explorer, customer_segments


@dataclass
class CustomerData:

    customers: pd.DataFrame
    summary: pd.DataFrame
    review: CancellationReview
    catalog: pd.Series
    window: tuple
    reference_date: pd.Timestamp
    test_predictions: pd.DataFrame
    test_window: pd.Series      # None if the model artifact is unavailable
    pca_variance: list          # None if the clustering artifact is unreadable


def load_customer_data():

    review = load_reviewed_transactions()
    window = load_observation_window()

    # The prediction record is an extra: a model problem must not hide the
    # customer pages.
    try:
        windows = evaluation_windows(load_artifact())
        test_window = windows.set_index("Cohort").loc["Testing"]
    except DataError:
        test_window = None

    return CustomerData(
        customers=validate_customers(load_customers()),
        summary=load_segments(),
        review=review,
        catalog=product_catalog(review.purchases, review.negatives),
        window=window,
        # Recency was measured one day after the last purchase (notebook 03).
        reference_date=pd.Timestamp(window[1]) + pd.Timedelta(days=1),
        test_predictions=load_predictions(),
        test_window=test_window,
        pca_variance=load_pca_explained_variance(),
    )


def render():

    page_header(
        "BUSINESS INTELLIGENCE",
        "Customer Intelligence",
        "Understand the four customer segments, find customers and inspect "
        "one customer's history.",
    )

    try:
        data = load_customer_data()
    except DataError as error:
        show_data_error(error)
        return

    start, end = data.window

    st.caption(
        f":material/history: Full observation period {start:%d %b %Y} – "
        f"{end:%d %b %Y} · recency measured at "
        f"{data.reference_date:%d %b %Y} · identified customers only · gross "
        "purchase value, not net revenue or profit"
    )

    segments_tab, explorer_tab, profile_tab = st.tabs([
        ":material/donut_small: Segmentation",
        ":material/person_search: Customer Explorer",
        ":material/account_circle: Customer 360",
    ])

    with segments_tab:
        customer_segments.render(data)

    with explorer_tab:
        customer_explorer.render(data)

    with profile_tab:
        customer_360.render(data)

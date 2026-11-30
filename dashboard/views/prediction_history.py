"""Explorer for the stored historical test predictions."""

import streamlit as st

from components.downloads import csv_download
from components.filters import range_inputs, reset_button, widget_key
from components.layout import empty_state, section_header
from components.metrics import format_count, format_currency, metric_row
from components.tables import count_column, money_column
from services.filtering import range_errors
from services.prediction_service import (
    DEFAULT_MODEL,
    MODEL_COLUMNS,
    OUTCOMES,
    TARGET,
    HistoryFilters,
    history_table,
)


SCOPE = "ph"

SORT_OPTIONS = {
    "Absolute error": "AbsoluteError",
    "Actual 90-day value": TARGET,
    "180-day monetary": "Monetary",
    "180-day frequency": "Frequency",
    "180-day recency": "Recency",
    "Customer ID": "CustomerID",
}

DEFAULT_SORT = "Absolute error"

EXPORT_NAMES = {
    "Recency": "Recency_180d",
    "Frequency": "Frequency_180d",
    "Monetary": "Monetary_180d_GBP",
    TARGET: "ActualNext90d_GBP",
    "Predicted_Baseline": "Predicted_Baseline_GBP",
    "Predicted_Linear": "Predicted_Linear_GBP",
    "Predicted_RF": "Predicted_RF_GBP",
}


def render_filters():

    with st.container(border=True):
        model_box, outcome_box, id_box = st.columns([2, 1.2, 1])

        model = model_box.selectbox(
            "Error measured for", list(MODEL_COLUMNS),
            index=list(MODEL_COLUMNS).index(DEFAULT_MODEL),
            key=widget_key(SCOPE, "model"), persist_state="session",
        )
        outcome = outcome_box.selectbox(
            "Actual outcome", OUTCOMES,
            key=widget_key(SCOPE, "outcome"), persist_state="session",
        )
        id_query = id_box.text_input(
            "Customer ID contains", placeholder="e.g. 1234",
            key=widget_key(SCOPE, "id"), persist_state="session",
        )

        recency_box, frequency_box, monetary_box = st.columns(3)
        recency = range_inputs(
            recency_box, SCOPE, "recency", "180-day recency", 1
        )
        frequency = range_inputs(
            frequency_box, SCOPE, "frequency", "180-day frequency", 1
        )
        monetary = range_inputs(
            monetary_box, SCOPE, "monetary", "180-day £", 100.0, "%.2f"
        )

        sort_box, order_box, reset_box = st.columns(
            [2, 1, 1], vertical_alignment="bottom"
        )
        sort_label = sort_box.selectbox(
            "Sort by", list(SORT_OPTIONS),
            key=widget_key(SCOPE, "sort"), persist_state="session",
        )
        ascending = order_box.toggle(
            "Ascending", key=widget_key(SCOPE, "ascending"),
            persist_state="session",
        )

        filters = HistoryFilters(
            id_query=id_query,
            outcome=outcome,
            recency=recency,
            frequency=frequency,
            monetary=monetary,
        )

        with reset_box:
            reset_button(
                SCOPE,
                changed=(
                    filters != HistoryFilters()
                    or model != DEFAULT_MODEL
                    or sort_label != DEFAULT_SORT
                    or ascending
                ),
            )

    return model, filters, SORT_OPTIONS[sort_label], ascending


def render(data):

    section_header(
        "Historical Test Customers",
        "What the models predicted from 180 days of history, and what each "
        "customer actually bought in the following 90 days. These are stored "
        "results, not new simulations.",
    )

    model, filters, sort_column, ascending = render_filters()

    errors = range_errors({
        "Recency": filters.recency,
        "Frequency": filters.frequency,
        "Monetary": filters.monetary,
    })

    if errors:
        for message in errors:
            st.error(message, icon=":material/error:")
        return

    selected = history_table(data.test, model, filters)

    if selected.empty:
        empty_state(
            "No test customers match these filters. Widen them or use Reset "
            "filters."
        )
        return

    selected = selected.sort_values(
        [sort_column] if sort_column == "CustomerID"
        else [sort_column, "CustomerID"],
        ascending=ascending,
    )

    metric_row([
        dict(
            label="Customers Selected",
            value=format_count(len(selected)),
            description=f"Of {len(data.test):,} test customers.",
        ),
        dict(
            label="Mean Actual Value",
            value=format_currency(selected[TARGET].mean()),
        ),
        dict(
            label="Mean Predicted Value",
            value=format_currency(selected[MODEL_COLUMNS[model]].mean()),
            description=model,
        ),
        dict(
            label="MAE in Selection",
            value=format_currency(selected["AbsoluteError"].mean()),
            description=(
                f"{model}, selected customers only. The official test MAE "
                "covers all test customers."
            ),
        ),
    ])

    columns = [
        "CustomerID", "Recency", "Frequency", "Monetary", TARGET,
        *MODEL_COLUMNS.values(), "Error", "AbsoluteError",
    ]
    table = selected[columns]

    st.dataframe(
        table,
        hide_index=True,
        height=420,
        column_config={
            "CustomerID": "Customer ID",
            "Recency": count_column("180-day recency"),
            "Frequency": count_column("180-day frequency"),
            "Monetary": money_column("180-day monetary"),
            TARGET: money_column("Actual next 90 days"),
            "Predicted_Baseline": money_column("Baseline"),
            "Predicted_Linear": money_column("Linear"),
            "Predicted_RF": money_column("Random forest"),
            "Error": money_column("Predicted − actual"),
            "AbsoluteError": money_column("Absolute error"),
        },
    )

    export = table.rename(columns=EXPORT_NAMES)
    export.insert(len(export.columns), "ErrorModel", model)

    # The model choice only changes the error columns, not the selection.
    suffix = "" if filters == HistoryFilters() else "_filtered"

    csv_download(
        "Selected test customers",
        export,
        f"retailiq_historical_test_predictions{suffix}.csv",
        key="ph_export",
    )

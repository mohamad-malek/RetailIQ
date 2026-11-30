"""CSV download rows. Files are generated only when the button is clicked."""

import streamlit as st

from components.metrics import format_count
from services.export_service import to_csv_bytes


def csv_download(title, table, file_name, key):
    """A labelled row with a download button for ``table``."""

    label, button = st.columns([3, 1], vertical_alignment="center")
    label.markdown(f"**{title}** · {format_count(len(table))} rows")
    button.download_button(
        "Download CSV",
        data=lambda: to_csv_bytes(table),
        file_name=file_name,
        mime="text/csv",
        icon=":material/download:",
        key=key,
        on_click="ignore",
        width="stretch",
    )


def text_download(title, make_text, file_name, key, mime="text/markdown"):
    """A labelled row with a download button for generated text.

    make_text: a function returning the text, called only on download.
    """

    label, button = st.columns([3, 1], vertical_alignment="center")
    label.markdown(f"**{title}**")
    button.download_button(
        "Download",
        data=lambda: make_text().encode("utf-8"),
        file_name=file_name,
        mime=mime,
        icon=":material/description:",
        key=key,
        on_click="ignore",
        width="stretch",
    )

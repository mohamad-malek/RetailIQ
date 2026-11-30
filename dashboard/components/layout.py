"""Reusable page structure: headers, panels, cards and messages."""

import re
from contextlib import contextmanager

import streamlit as st


_MARKDOWN_SPECIALS = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$:])")


def escape_markdown(text):
    """Show data values literally inside Markdown (for example "$" or "*")."""

    return _MARKDOWN_SPECIALS.sub(r"\\\1", str(text))


def page_header(section, title, description):

    st.caption(f":primary[**{section}**]")
    st.title(title, anchor=False)
    st.markdown(description)


def section_header(title, description=None, icon=None):

    st.subheader(f"{icon} {title}" if icon else title, anchor=False)

    if description:
        st.caption(description)


@contextmanager
def panel(title, description=None, icon=None):
    """A bordered card that stretches to the height of its row."""

    with st.container(border=True, height="stretch"):
        section_header(title, description, icon)
        yield


def card_grid(items, render_item, per_row=3):
    """Lay out items as equal-height cards, ``per_row`` at a time."""

    for first in range(0, len(items), per_row):
        columns = st.columns(per_row)

        for column, item in zip(columns, items[first:first + per_row]):
            with column, st.container(border=True, height="stretch"):
                render_item(item)


def show_data_error(error):

    st.error(
        f"This page cannot be displayed. {escape_markdown(error)}",
        icon=":material/error:",
    )
    st.caption(
        "Check that the notebook exports in data/processed and outputs/tables "
        "are present and unchanged."
    )


def empty_state(message):

    st.info(message, icon=":material/filter_alt_off:")


def key_findings(title, findings, icon=":material/lightbulb:"):
    """A highlighted box with the most important findings of a page.

    findings: Markdown strings; each becomes one bullet.
    """

    with st.container(border=True):
        section_header(title, icon=icon)
        st.markdown("\n".join(f"- {finding}" for finding in findings))

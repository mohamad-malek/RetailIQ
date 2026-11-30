"""Shared column formats for ``st.dataframe`` tables."""

import streamlit as st


def money_column(label):

    return st.column_config.NumberColumn(label, format="£%,.2f")


def count_column(label):

    return st.column_config.NumberColumn(label, format="%,d")


def share_column(label="Share", decimals=2):

    return st.column_config.NumberColumn(label, format=f"%.{decimals}f%%")


def date_column(label):

    return st.column_config.DatetimeColumn(label, format="DD MMM YYYY HH:mm")

"""Shared explanation of the cancellation review."""

import streamlit as st


def matching_method():

    with st.expander(
        "How the cancellation review works", icon=":material/rule:"
    ):
        st.markdown(
            """
A purchase line is a **candidate** for a negative line when the customer,
StockCode, unit price and quantity are identical and the purchase is not later
than the negative line.

- **Likely match:** one candidate on each side, so the pair is unambiguous.
- **Ambiguous:** candidates exist, but more than one pairing is possible. No
  pair is chosen.
- **No match:** no candidate in the data.

**Limitations.** The dataset does not link cancellations to purchases, so a
likely match is an inference and not a confirmation. Partial returns, split
returns, price changes and purchases made before December 2010 are not matched.
No time limit is applied. Matching uses the full dataset regardless of page
filters. It is retrospective and must not be used as a historical prediction
feature.
"""
        )

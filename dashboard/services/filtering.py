"""Small filtering helpers shared by the explorer pages."""

import pandas as pd


def within(series, bounds):
    """Inclusive range mask; a ``None`` bound is open."""

    low, high = bounds
    mask = pd.Series(True, index=series.index)

    if low is not None:
        mask &= series >= low

    if high is not None:
        mask &= series <= high

    return mask


def contains_text(series, query):
    """Rows whose text contains ``query`` literally; blank matches all."""

    query = query.strip()

    if not query:
        return pd.Series(True, index=series.index)

    return series.str.contains(query, regex=False)


def range_errors(ranges):
    """Messages for ranges whose minimum exceeds the maximum.

    ranges: mapping of label to (minimum, maximum).
    """

    return [
        f"{label}: the minimum is greater than the maximum."
        for label, (low, high) in ranges.items()
        if low is not None and high is not None and low > high
    ]

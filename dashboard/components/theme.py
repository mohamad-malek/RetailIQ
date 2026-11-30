"""Chart colours that stay readable in both the light and the dark theme.

Up to v1.3 the charts used Streamlit's placeholder colours ``#000001`` …
``#000005``, which the browser replaces with the active theme's
``chartCategoricalColors``. In Streamlit 1.67.0 that replacement is applied
again to the *already replaced* figure when the user switches theme, so the
placeholders are gone and the chart keeps the previous theme's colours until
the page is reloaded (see ``PlotlyChart`` in the Streamlit frontend). Axis
and text colours still change, because Streamlit rebuilds the template.

The dashboard therefore uses fixed mid-tone colours. Each one has a contrast
ratio of at least 3:1 (the WCAG level for graphics) against the page and card
backgrounds of *both* themes in ``.streamlit/config.toml``; the tests check
this. They do not depend on the theme, so a theme switch cannot leave them
stale.
"""

INDIGO = "#6366F1"
EMERALD = "#059669"
AMBER = "#C2700A"
ROSE = "#E5395A"
SKY = "#0B8BD0"

PALETTE = [INDIGO, EMERALD, AMBER, ROSE, SKY]

# Semantic roles

PRIMARY = INDIGO
NEGATIVE = ROSE
FLAGGED = AMBER

# Readable on both backgrounds, used for secondary comparison series.

NEUTRAL = "rgba(148, 163, 184, 0.75)"

# Consistent prediction model colours

MODEL_COLORS = {
    "Median Baseline": NEUTRAL,
    "Multiple Linear Regression": INDIGO,
    "Random Forest": SKY,
}

# Consistent customer segment colours

SEGMENT_COLORS = {
    "High-Value Loyal Customers": EMERALD,
    "Established Repeat Customers": INDIGO,
    "Recent Low-Value Customers": AMBER,
    "Inactive Low-Value Customers": ROSE,
}

# The closest named badge colour for each segment

SEGMENT_BADGES = {
    "High-Value Loyal Customers": "green",
    "Established Repeat Customers": "primary",
    "Recent Low-Value Customers": "orange",
    "Inactive Low-Value Customers": "red",
}

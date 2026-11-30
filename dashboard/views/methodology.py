"""About and Methodology: research context, methods and system reference."""

import sys
from importlib import metadata

import pandas as pd
import streamlit as st

from components.layout import (
    card_grid,
    page_header,
    section_header,
    show_data_error,
)
from components.metrics import format_count, format_currency
from services.data_service import (
    DataError,
    load_final_cleaning_summary,
    load_model_results,
    load_observation_window,
    load_segments,
)
from services.prediction_service import (
    FORECAST_DAYS,
    LOOKBACK_DAYS,
    evaluation_windows,
    load_artifact,
)


RESEARCH_TITLE = (
    "E-Commerce Marketing Decision Support Through RFM-Based Customer "
    "Segmentation and Future Purchase-Value Prediction"
)

PROJECT_CODE = "MIS-DA-08"

EDITION = "RetailIQ v1.0 — Academic Edition"
EDITION_NOTE = "Academic release following development version v1.3."

# Confirmed by the project owner for this release (Phase 4).
ACADEMIC_DETAILS = [
    ("Student", "Mohamad Malek"),
    ("Supervisor", "Ali Al Mosawi"),
    ("University", "Lebanese University"),
    ("Faculty", "Faculty of Economics and Business Administration"),
    ("Branch", "First Branch"),
    ("Specialization", "Management Information Systems"),
    ("Academic year", "Fall 2026–2027"),
]

DATASET_CITATION = (
    "Chen, D. (2015). *Online Retail* [Dataset]. UCI Machine Learning "
    "Repository. https://doi.org/10.24432/C5BW33"
)
DATASET_URL = "https://archive.ics.uci.edu/dataset/352/online+retail"

WORKFLOW = [
    (":material/cleaning_services:", "Data preparation",
     "Notebook 01 · Data Quality Center",
     "Quality checks, cleaning, separation of returns and non-merchandise."),
    (":material/query_stats:", "Analysis",
     "Notebooks 02–03 · Purchase Analytics",
     "Exploratory analysis and full-period RFM."),
    (":material/hub:", "Segmentation",
     "Notebook 04 · Customer Intelligence",
     "log1p, standardisation, K-Means with four segments."),
    (":material/insights:", "Prediction",
     "Notebook 05 · Predictive Intelligence",
     "180-day features, 90-day target, three models."),
    (":material/science:", "Evaluation",
     "Notebooks 04–05 · Model Evaluation",
     "Validation scores, stability, tests, sensitivity."),
    (":material/campaign:", "Marketing decisions",
     "Dashboard · Marketing Strategy",
     "Proposed campaigns and reviewable audiences."),
]

CRISP_DM = [
    ("Business understanding", "Research problem and objectives; marketing "
     "questions behind the dashboard."),
    ("Data understanding", "Notebook 01 (structure, quality report) and "
     "notebook 02 (exploratory analysis)."),
    ("Data preparation", "Notebook 01 (cleaning) and notebook 03 (RFM "
     "features)."),
    ("Modelling", "Notebook 04 (K-Means segmentation) and notebook 05 "
     "(regression models)."),
    ("Evaluation", "Validation scores, stability, temporal testing, "
     "hypothesis tests and sensitivity analysis (notebooks 04–05)."),
    ("Deployment", "This RetailIQ dashboard, which reads the exported results "
     "and saved models."),
]

PACKAGES = [
    "streamlit", "plotly", "pandas", "numpy", "scikit-learn", "scipy",
    "joblib",
]


def load_facts():

    window = load_observation_window()
    artifact = load_artifact()

    return {
        "window": window,
        "final": load_final_cleaning_summary(),
        "segments": load_segments(),
        "metrics": load_model_results().set_index("Model"),
        "windows": evaluation_windows(artifact).set_index("Cohort"),
    }


def render_workflow():
    """Six stages in a fixed 3 × 2 grid.

    Each card names the stage that follows it, so the sequence stays clear
    when the columns stack on a narrow screen; no free-standing arrows can be
    separated from their cards.
    """

    section_header(
        "Research Workflow",
        "Each stage uses the outputs of the one before it, from raw "
        "transactions to marketing decisions.",
    )

    def card(position):
        icon, title, where, text = WORKFLOW[position]
        number = position + 1

        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(f"Step {number} of {len(WORKFLOW)}", color="primary")
        st.markdown(f"**{icon} {title}**")
        st.caption(where)
        st.markdown(text)

        if number < len(WORKFLOW):
            st.caption(
                f":material/arrow_forward: Next: **{WORKFLOW[number][1]}**"
            )
        else:
            st.caption(":material/flag: Final output of the research workflow")

    card_grid(list(range(len(WORKFLOW))), card, per_row=3)


def render_research(facts):

    start, end = facts["window"]

    title_box, details_box = st.columns([1.6, 1])

    with title_box, st.container(border=True, height="stretch"):
        st.caption(":primary[**RESEARCH TITLE**]")
        st.markdown(f"### {RESEARCH_TITLE}")
        st.markdown(
            f"**Project:** {PROJECT_CODE} · **Data:** UCI Online Retail, "
            f"{start:%d %b %Y} – {end:%d %b %Y} · **Currency:** GBP"
        )
        st.badge(EDITION, icon=":material/school:", color="primary")
        st.caption(EDITION_NOTE + " Not a production release.")

    with details_box, st.container(border=True, height="stretch"):
        st.caption(":primary[**ACADEMIC DETAILS**]")
        st.markdown("  \n".join(
            f"**{label}:** {value}" for label, value in ACADEMIC_DETAILS
        ))

    left, right = st.columns(2)

    with left, st.container(border=True, height="stretch"):
        section_header("Background", icon=":material/history_edu:")
        st.markdown(
            "Online retailers record every transaction, but raw transaction "
            "logs do not tell a marketing team which customers to retain, "
            "develop or reactivate, or how much a customer is likely to buy "
            "next. Recency, Frequency and Monetary value (RFM) summarise "
            "purchasing behaviour in three numbers that can be used both to "
            "group customers and to predict their next purchases."
        )

    with right, st.container(border=True, height="stretch"):
        section_header("Research Problem", icon=":material/help_center:")
        st.markdown(
            "How can historical transaction data of an online retailer be "
            "turned into evidence-based marketing decisions, by segmenting "
            "customers on their purchasing behaviour and estimating their "
            "near-future purchase value, while stating clearly what the "
            "historical data can and cannot show?"
        )

    left, right = st.columns(2)

    with left, st.container(border=True, height="stretch"):
        section_header("Research Objectives", icon=":material/flag:")
        st.markdown(
            f"""
1. Assess and clean the transaction data transparently.
2. Describe purchasing behaviour and calculate customer-level RFM features.
3. Segment customers with K-Means and interpret the segments commercially.
4. Predict each customer's gross purchase value over the next
   {FORECAST_DAYS} days from the previous {LOOKBACK_DAYS} days, using a
   chronological test.
5. Test hypotheses about RFM and future value, and compare the models.
6. Provide a dashboard that supports, but does not replace, marketing
   decisions.
"""
        )

    with right, st.container(border=True, height="stretch"):
        section_header("Project Scope", icon=":material/crop_free:")
        st.markdown(
            f"""
- **In scope:** identified customers' eligible merchandise purchases,
  {start:%B %Y} to {end:%B %Y}; segmentation; {FORECAST_DAYS}-day
  purchase-value prediction; statistical tests; a decision-support dashboard.
- **Out of scope:** net revenue, cost and profit; churn probability; lifetime
  value; campaign execution and measured campaign results; customers without a
  CustomerID.
"""
        )

    render_workflow()

    section_header(
        "CRISP-DM Methodology",
        "How the project's stages map onto the six CRISP-DM phases "
        "(the mapping is this dashboard's summary of the notebooks).",
    )
    st.dataframe(
        pd.DataFrame(CRISP_DM, columns=["Phase", "In this project"]),
        hide_index=True,
        column_config={
            "In this project": st.column_config.TextColumn(width="large")
        },
    )


def render_data(facts):

    start, end = facts["window"]
    final = facts["final"]

    section_header("Dataset", icon=":material/dataset:")
    st.markdown(
        f"""
The **UCI Online Retail** dataset contains
{format_count(final['Original transaction records'])} transaction lines of a
UK-based, non-store online retailer between {start:%d %B %Y} and
{end:%d %B %Y}. The company mainly sells unique all-occasion gifts, and many
of its customers are wholesalers. Prices are in **pounds sterling (GBP)**.

**Source:** {DATASET_CITATION}. Licensed under CC BY 4.0.
[Dataset page]({DATASET_URL}).
"""
    )

    section_header(
        "Data Preparation",
        "Details and record counts are in the Data Quality Center.",
        icon=":material/cleaning_services:",
    )
    st.markdown(
        f"""
1. Remove exact duplicate rows, rows without a CustomerID, rows with a
   non-positive unit price and rows with zero quantity.
2. Separate cancellation and negative-quantity lines into their own file.
3. Set aside non-merchandise codes (postage, carriage, manual adjustments,
   bank charges, discounts, commission).
4. Result: {format_count(final['Final purchase records'])} eligible purchase
   lines from {format_count(final['Unique purchasing customers'])} customers,
   with line value = Quantity × UnitPrice.
"""
    )

    section_header("RFM Features", icon=":material/functions:")

    left, right = st.columns(2)

    with left:
        st.markdown("**Recency** (days since the last purchase)")
        st.latex(r"R = \text{reference date} - \text{date of last purchase}")
        st.markdown("**Frequency** (distinct purchase invoices)")
        st.latex(r"F = \left|\{\text{purchase invoices}\}\right|")
        st.markdown("**Monetary** (gross purchase value, £)")
        st.latex(r"M = \sum_{\text{lines}} \text{Quantity} \times "
                 r"\text{UnitPrice}")

    with right:
        windows = facts["windows"]
        st.dataframe(
            pd.DataFrame({
                "": ["Used for", "Purchases counted", "Reference date",
                     "Source file"],
                "Segmentation RFM": [
                    "K-Means segments", "Whole observation period",
                    "10 Dec 2011 (day after the last purchase)",
                    "segmented_customers.csv",
                ],
                "Predictive RFM": [
                    "Prediction models",
                    f"{LOOKBACK_DAYS} days before a cutoff",
                    f"The cutoff ({windows.loc['Training', 'Cutoff']:%d %b %Y}"
                    f" or {windows.loc['Testing', 'Cutoff']:%d %b %Y})",
                    "prediction_train.csv, test_predictions.csv",
                ],
            }),
            hide_index=True,
        )
        st.warning(
            "The two RFM versions are not interchangeable. Full-period values "
            "must never be fed into the prediction models.",
            icon=":material/warning:",
        )

    section_header("Transformation for Clustering", icon=":material/tune:")

    left, right = st.columns(2)

    with left:
        st.markdown("**log1p** reduces the long right tails of all three "
                    "features and is defined at zero:")
        st.latex(r"x' = \ln(1 + x)")

    with right:
        st.markdown("**Standardisation** gives each transformed feature mean 0 "
                    "and standard deviation 1, so none dominates distances:")
        st.latex(r"z = \frac{x' - \bar{x}'}{s_{x'}}")


def render_methods(facts):

    metrics = facts["metrics"]
    windows = facts["windows"]
    segments = facts["segments"]

    left, right = st.columns(2)

    with left, st.container(border=True, height="stretch"):
        section_header("K-Means Segmentation", icon=":material/hub:")
        st.markdown(
            "K-Means places K centres and assigns each customer to the "
            "nearest one, minimising the within-cluster sum of squared "
            "distances (inertia):"
        )
        st.latex(r"\min \sum_{k=1}^{K} \sum_{x_i \in C_k} \lVert x_i - "
                 r"\mu_k \rVert^2")
        st.markdown(
            f"""
- **Choosing K:** K = 2 to 8 were compared with **inertia** (elbow), the
  **silhouette score** (how much closer a customer is to its own cluster than
  to the next; higher is better) and the **Davies-Bouldin index** (average
  similarity of each cluster to its most similar one; lower is better).
- **Stability:** the **Adjusted Rand Index** (agreement between two
  groupings, corrected for chance) across random starts and 80% subsamples.
- **Decision:** K = 4 ({len(segments)} named segments) is a business-oriented
  compromise. K = 2 scored better on the internal scores, so four clusters are
  not the statistical optimum.
- **PCA** projects the three standardised features onto two axes for the
  customer map only. It did not decide the segments.
"""
        )

    with right, st.container(border=True, height="stretch"):
        section_header("Temporal Purchase-Value Prediction",
                       icon=":material/insights:")
        st.markdown(
            f"""
- **Features:** {LOOKBACK_DAYS}-day Recency, Frequency and Monetary before a
  cutoff. **Target:** gross purchase value in the next {FORECAST_DAYS} days
  (£0 if none).
- **Training cohort:** cutoff
  {windows.loc['Training', 'Cutoff']:%d %b %Y}; **testing cohort:** cutoff
  {windows.loc['Testing', 'Cutoff']:%d %b %Y}. History windows include their
  first day and end before the cutoff; outcome windows start on the cutoff and
  exclude their end date.
- **Models:** Median Baseline, Multiple Linear Regression and Random Forest
  (300 trees, minimum 5 customers per leaf). Negative predictions are set to
  £0.
- **Best observed model by test MAE:** Multiple Linear Regression,
  {format_currency(metrics.loc['Multiple Linear Regression', 'MAE'])}. This
  ranking comes from one historical test cohort, not from independent
  validation.
"""
        )

    section_header(
        "Model Evaluation Metrics",
        "y is the actual 90-day value, ŷ the prediction and ȳ the mean actual "
        "value.",
        icon=":material/straighten:",
    )

    columns = st.columns(3)
    formulas = [
        ("Mean Absolute Error (primary)",
         r"\text{MAE} = \frac{1}{n}\sum_{i=1}^{n} \lvert y_i - \hat{y}_i "
         r"\rvert",
         "Average size of an error, in pounds."),
        ("Root Mean Squared Error",
         r"\text{RMSE} = \sqrt{\frac{1}{n}\sum_{i=1}^{n} "
         r"(y_i - \hat{y}_i)^2}",
         "Penalises large errors more strongly."),
        ("Coefficient of determination",
         r"R^2 = 1 - \frac{\sum (y_i - \hat{y}_i)^2}"
         r"{\sum (y_i - \bar{y})^2}",
         "Share of variation explained; below 0 is worse than the mean."),
    ]

    for column, (name, formula, note) in zip(columns, formulas):
        with column, st.container(border=True, height="stretch"):
            st.markdown(f"**{name}**")
            st.latex(formula)
            st.caption(note)

    with st.container(border=True):
        section_header("Statistical Hypothesis Testing",
                       icon=":material/functions:")
        st.markdown(
            """
- **H1–H3:** one-sided **Spearman rank correlations** between each 180-day
  feature and the 90-day outcome in the testing cohort, with the **Holm**
  adjustment for testing three hypotheses together; α = 0.05. All three were
  supported.
- **H4:** a **paired bootstrap** (10,000 customer-level resamples) of the
  difference in absolute error between Linear Regression and Random Forest,
  with a 95% percentile interval and a one-sided p-value. H4 (Random Forest is
  more accurate) was **not supported**.
- Results and their correct reading are on the Model Evaluation page.
"""
        )


def package_versions():

    rows = [("Python", sys.version.split()[0])]

    for name in PACKAGES:
        try:
            rows.append((name, metadata.version(name)))
        except metadata.PackageNotFoundError:
            rows.append((name, "not installed"))

    return pd.DataFrame(rows, columns=["Component", "Installed version"])


def render_system(facts):

    section_header("Marketing Decision-Support Application",
                   icon=":material/dashboard:")
    st.markdown(
        """
| Page | Purpose |
|---|---|
| Executive Overview | Headline figures and strategic summary |
| Purchase Analytics | Filterable trends, markets, products and returns |
| Customer Intelligence | Segments, customer explorer and Customer 360 |
| Predictive Intelligence | Test performance, history and simulator |
| Marketing Strategy | Segment strategies, templates and campaign planner |
| Model Evaluation | Clustering, prediction, tests and sensitivity |
| Data Quality Center | Quality issues, cleaning and cancellation review |
| About & Methodology | This reference |
"""
    )

    section_header("System Architecture", icon=":material/account_tree:")
    st.markdown(
        """
- **Notebooks** produce every analytical result once: cleaned data, RFM,
  segments, models and tables in `data/processed`, `outputs/tables` and
  `models`.
- **Services** (`dashboard/services`) load these files with schema checks and
  caching, and perform filtering and aggregation without any user interface
  code.
- **Components** (`dashboard/components`) provide shared headers, cards,
  charts, tables, filters and downloads. Native elements follow the light or
  dark theme; chart colours are fixed mid-tones readable in both.
- **Views** (`dashboard/views`) arrange one page or tab each.
- The dashboard reads but never changes the analytical files. The models are
  checked against their exported predictions when loaded and are never
  retrained.
"""
    )

    st.dataframe(package_versions(), hide_index=True)

    section_header("Scientific Limitations", icon=":material/info:")
    st.markdown(
        """
- One retailer, one year (2010–2011); identified customers only.
- Gross purchase value still includes purchases with a likely matching
  cancellation; these matches are inferred, not confirmed. A supplementary
  sensitivity analysis (notebook 06, see Model Evaluation) tested how robust
  the conclusions are to excluding them; it does not replace the official
  results.
- K = 4 is not the statistically optimal number of clusters.
- One chronological test split, overlapping customers and a model ranking
  chosen on the same test cohort.
- Hypothesis tests show associations, not causes.
- No campaign has been run, so no marketing effect has been measured.
"""
    )

    section_header("Interpreting Historical Results", icon=":material/school:")
    st.dataframe(
        pd.DataFrame([
            ("Full-period segmentation RFM",
             "180-day predictive RFM",
             "Different windows and reference dates; never mixed."),
            ("Gross purchase value",
             "Net revenue and profit",
             "Returns, costs and margins are not deducted."),
            ("Proposed marketing strategies",
             "Measured campaign outcomes",
             "Strategies are untested proposals."),
            ("Historical predictions (2011)",
             "Current customer behaviour",
             "Results describe the past; recompute before use."),
        ], columns=["This", "Is not", "Why"]),
        hide_index=True,
    )


def render():

    page_header(
        "RESEARCH & VALIDATION",
        "About & Methodology",
        "The research behind RetailIQ: aims, data, methods, system and the "
        "limits of what the results can show.",
    )

    try:
        facts = load_facts()
    except DataError as error:
        show_data_error(error)
        return

    research_tab, data_tab, methods_tab, system_tab = st.tabs([
        ":material/menu_book: Research",
        ":material/dataset: Data & Features",
        ":material/science: Methods",
        ":material/account_tree: System & Interpretation",
    ])

    with research_tab:
        render_research(facts)

    with data_tab:
        render_data(facts)

    with methods_tab:
        render_methods(facts)

    with system_tab:
        render_system(facts)

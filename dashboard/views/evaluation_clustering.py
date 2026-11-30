"""Clustering evaluation tab: preprocessing, candidate K, stability, result."""

import plotly.graph_objects as go
import streamlit as st

from components.charts import render_chart
from components.layout import panel, section_header
from components.metrics import format_count, metric_row
from components.tables import count_column, money_column, share_column
from components.theme import AMBER, EMERALD, INDIGO, NEUTRAL, ROSE, SKY
from services.evaluation_service import (
    FINAL_K,
    assignment_agreement,
    candidate_sizes,
    cluster_centres,
    scaler_parameters,
    skewness,
)


SIZE_COLORS = [INDIGO, SKY, EMERALD, AMBER, ROSE]

# column -> (title, axis label, which direction is better)
QUALITY_CHARTS = {
    "Inertia": ("Elbow: Inertia", "Within-cluster sum of squares",
                "Always falls as K grows; look for the bend."),
    "Silhouette": ("Silhouette Score", "Silhouette (higher is better)",
                   "Higher means tighter, better separated clusters."),
    "Davies_Bouldin": ("Davies-Bouldin Index", "Index (lower is better)",
                       "Lower means clusters are more distinct."),
}


def render_preprocessing(data):

    section_header(
        "Preprocessing and Feature Space",
        "K-Means works on distances, so skewed features on different scales "
        "are transformed first. These steps are those of notebook 04.",
    )

    steps = [
        (":material/table_chart:", "1 · Full-period RFM",
         f"{len(data.customers):,} customers; recency measured on "
         f"{data.segmentation['reference_date']}."),
        (":material/functions:", "2 · log1p transform",
         "x′ = ln(1 + x) reduces the long right tails."),
        (":material/straighten:", "3 · Standardise",
         "z = (x′ − mean) ÷ standard deviation, so each feature counts "
         "equally."),
        (":material/hub:", f"4 · K-Means, K = {FINAL_K}",
         f"{data.segmentation['model'].n_init} initialisations, random state "
         f"{data.segmentation['model'].random_state}."),
    ]

    for column, (icon, title, text) in zip(st.columns(len(steps)), steps):
        with column, st.container(border=True, height="stretch"):
            st.markdown(f"**{icon} {title}**")
            st.caption(text)

    left, right = st.columns(2)

    with left, panel(
        "Skewness Before and After log1p",
        "Computed by the dashboard from segmented_customers.csv. Zero means "
        "symmetric.",
    ):
        st.dataframe(
            skewness(data.customers),
            hide_index=True,
            column_config={
                "Original": st.column_config.NumberColumn(format="%.3f"),
                "AfterLog1p": st.column_config.NumberColumn(
                    "After log1p", format="%.3f"
                ),
            },
        )

    with right, panel(
        "Saved Scaler Parameters",
        "Mean and standard deviation in log1p units, read from "
        "kmeans_model.joblib.",
    ):
        st.dataframe(
            scaler_parameters(data.segmentation),
            hide_index=True,
            column_config={
                "MeanLog1p": st.column_config.NumberColumn(
                    "Mean (log1p)", format="%.4f"
                ),
                "SDLog1p": st.column_config.NumberColumn(
                    "SD (log1p)", format="%.4f"
                ),
            },
        )


def quality_chart(evaluation, column, axis_title):

    final = evaluation[evaluation["K"] == FINAL_K]
    fig = go.Figure()
    fig.add_scatter(
        x=evaluation["K"], y=evaluation[column], mode="lines+markers",
        name="Candidate K", line=dict(color=INDIGO),
        hovertemplate="K = %{x}<br>%{y:,.4f}<extra></extra>",
    )
    fig.add_scatter(
        x=final["K"], y=final[column], mode="markers", name="Selected K = 4",
        marker=dict(color=AMBER, size=14, symbol="diamond"),
        hovertemplate="Selected K = %{x}<br>%{y:,.4f}<extra></extra>",
    )
    fig.update_xaxes(title="Number of clusters (K)", dtick=1)
    fig.update_yaxes(title=axis_title)
    fig.update_layout(legend=dict(orientation="h", y=1.15, x=0))

    return fig


def render_candidates(data):

    section_header(
        "Candidate Numbers of Clusters",
        "Exported internal validation scores for K = 2 to 8 "
        "(cluster_evaluation.csv).",
    )

    columns = st.columns(len(QUALITY_CHARTS))

    for column, (metric, (title, axis, note)) in zip(
        columns, QUALITY_CHARTS.items()
    ):
        with column, panel(title, note):
            render_chart(
                quality_chart(data.cluster_evaluation, metric, axis),
                key=f"me_{metric.lower()}", height=300,
            )

    st.dataframe(
        data.cluster_evaluation,
        hide_index=True,
        column_config={
            "Inertia": st.column_config.NumberColumn(format="%,.1f"),
            "Silhouette": st.column_config.NumberColumn(format="%.4f"),
            "Davies_Bouldin": st.column_config.NumberColumn(
                "Davies-Bouldin", format="%.4f"
            ),
            "Smallest_Cluster": count_column("Smallest cluster (customers)"),
        },
    )


def render_sizes(data):

    sizes = candidate_sizes(data.candidate_profiles)

    with panel(
        "Cluster Sizes per Candidate",
        "Share of customers in each cluster, largest first "
        "(candidate_cluster_profiles.csv).",
        icon=":material/stacked_bar_chart:",
    ):
        fig = go.Figure()

        for rank in sorted(sizes["SizeRank"].unique()):
            part = sizes[sizes["SizeRank"] == rank]
            fig.add_bar(
                y=[f"K = {k}" for k in part["K"]],
                x=part["Customer_Share"],
                orientation="h",
                name=f"Cluster size rank {rank}",
                marker_color=SIZE_COLORS[(rank - 1) % len(SIZE_COLORS)],
                customdata=part[[
                    "Customers", "Recency_Median", "Frequency_Median",
                    "Monetary_Median", "Monetary_Share",
                ]].to_numpy(),
                texttemplate="%{x:.0f}%",
                textposition="inside",
                hovertemplate=(
                    "%{y}: %{customdata[0]:,} customers (%{x:.1f}%)<br>"
                    "Median recency %{customdata[1]:.0f} days · "
                    "%{customdata[2]:.0f} invoices · "
                    "£%{customdata[3]:,.2f}<br>"
                    "Value share %{customdata[4]:.1f}%<extra></extra>"
                ),
            )

        fig.update_layout(barmode="stack")
        fig.update_xaxes(title="Share of customers", ticksuffix="%",
                         range=[0, 100])
        fig.update_yaxes(autorange="reversed")
        render_chart(fig, key="me_sizes", height=300, show_legend=False)


def render_stability(data):

    stability = data.cluster_stability

    with panel(
        "Stability (Adjusted Rand Index)",
        "Agreement with the reference solution after 10 new random starts and "
        "10 refits on 80% subsamples. 1 means identical assignments.",
        icon=":material/balance:",
    ):
        fig = go.Figure()

        for prefix, name, color in [
            ("Initialization", "Random initialisation", INDIGO),
            ("Subsampling", "80% subsampling", SKY),
        ]:
            fig.add_scatter(
                x=stability["K"],
                y=stability[f"{prefix}_ARI_Mean"],
                error_y=dict(
                    type="data", array=stability[f"{prefix}_ARI_Std"],
                    color=color,
                ),
                mode="lines+markers",
                name=f"{name} (mean ± SD)",
                line=dict(color=color),
                hovertemplate="K = %{x}<br>Mean ARI %{y:.4f}<extra></extra>",
            )

        fig.add_scatter(
            x=stability["K"], y=stability["Subsampling_ARI_Min"],
            mode="markers", name="Lowest subsample ARI",
            marker=dict(color=NEUTRAL, symbol="x", size=9),
            hovertemplate="K = %{x}<br>Minimum %{y:.4f}<extra></extra>",
        )
        fig.update_xaxes(title="Number of clusters (K)", dtick=1)
        fig.update_yaxes(title="Adjusted Rand Index")
        fig.update_layout(legend=dict(orientation="h", y=1.2, x=0))
        render_chart(fig, key="me_stability", height=300)


def render_choice(data):

    scores = data.cluster_evaluation.set_index("K")
    stability = data.cluster_stability.set_index("K")
    sizes = data.candidate_profiles
    two = sizes[sizes["K"] == 2].sort_values("Customers", ascending=False)
    best_silhouette = int(scores["Silhouette"].idxmax())
    best_db = int(scores["Davies_Bouldin"].idxmin())

    with st.container(border=True):
        section_header("Why Four Clusters", icon=":material/rule:")
        st.markdown(
            f"""
- **The internal scores favour fewer clusters.** The best silhouette is at
  K = {best_silhouette} ({scores.loc[best_silhouette, 'Silhouette']:.3f},
  against {scores.loc[FINAL_K, 'Silhouette']:.3f} for K = {FINAL_K}), and the
  best Davies-Bouldin index is at K = {best_db}
  ({scores.loc[best_db, 'Davies_Bouldin']:.3f}, against
  {scores.loc[FINAL_K, 'Davies_Bouldin']:.3f}).
- **Two clusters are too coarse for marketing.** K = 2 splits customers
  {two['Customer_Share'].iloc[0]:.1f}% / {two['Customer_Share'].iloc[1]:.1f}%,
  roughly into "less active" and "more active", which supports only two
  different strategies.
- **Four clusters give four distinct strategies** (retention, growth,
  development, reactivation) with the smallest cluster still holding
  {format_count(scores.loc[FINAL_K, 'Smallest_Cluster'])} customers.
- **Stability is acceptable.** For K = {FINAL_K} the mean ARI is
  {stability.loc[FINAL_K, 'Initialization_ARI_Mean']:.3f} across random starts
  and {stability.loc[FINAL_K, 'Subsampling_ARI_Mean']:.3f} across subsamples
  (lowest {stability.loc[FINAL_K, 'Subsampling_ARI_Min']:.3f}). It is lower
  than for K = 2 and K = 3, and higher than for K = 5.
- **K = 3 also scores slightly better** on silhouette
  ({scores.loc[3, 'Silhouette']:.3f}) but offers one strategy group fewer.

**Conclusion.** Four clusters were selected as a business-oriented compromise:
more marketing granularity at acceptable stability. They were **not**
statistically optimal on the internal validation scores.
"""
        )


def render_final(data):

    section_header(
        "Final Four-Cluster Solution",
        "Official segment summary (segment_summary.csv) and the saved model's "
        "cluster centres.",
    )

    agreement = assignment_agreement(data.segmentation, data.customers)

    metric_row([
        dict(
            label="Assignments Reproduced",
            value=f"{agreement * 100:.2f}%",
            description=(
                "Share of customers whose exported segment the saved model "
                "assigns again (log1p, saved scaler, saved model)."
            ),
            icon=":material/task_alt:",
        ),
        dict(
            label="Final Inertia",
            value=f"{data.segmentation['model'].inertia_:,.1f}",
            description="Within-cluster sum of squares of the saved model.",
        ),
        dict(
            label="Silhouette (K = 4)",
            value=(
                f"{data.cluster_evaluation.set_index('K').loc[FINAL_K, 'Silhouette']:.3f}"
            ),
        ),
        dict(
            label="Smallest Segment",
            value=format_count(data.summary["Customers"].min()),
            description="Customers in the smallest of the four segments.",
        ),
    ])

    left, right = st.columns([1.4, 1])

    with left:
        st.dataframe(
            data.summary,
            hide_index=True,
            column_order=[
                "Segment", "Customers", "Customer_Share", "Recency_Median",
                "Frequency_Median", "Monetary_Median", "Monetary_Share",
            ],
            column_config={
                "Customers": count_column("Customers"),
                "Customer_Share": share_column("Customers"),
                "Recency_Median": count_column("Median recency"),
                "Frequency_Median": count_column("Median invoices"),
                "Monetary_Median": money_column("Median monetary"),
                "Monetary_Share": share_column("Value share"),
            },
        )

    with right:
        st.dataframe(
            cluster_centres(data.segmentation),
            hide_index=True,
            column_config={
                "Recency": st.column_config.NumberColumn(
                    "Centre recency (days)", format="%.1f"
                ),
                "Frequency": st.column_config.NumberColumn(
                    "Centre invoices", format="%.2f"
                ),
                "Monetary": money_column("Centre monetary"),
            },
        )
        st.caption(
            "Centres converted back from the standardised log space. They "
            "describe a typical customer, close to a geometric mean, and differ "
            "from the medians."
        )


def render_pca(data):

    variance = data.segmentation["pca"].explained_variance_ratio_

    st.info(
        f"**PCA is for display only.** The customer map on the Customer "
        f"Intelligence page projects the three standardised features onto two "
        f"principal components ({variance[0]:.1%} and {variance[1]:.1%} of the "
        f"variance, {variance.sum():.1%} together). K-Means ran on all three "
        "standardised features, not on the PCA coordinates, so overlapping "
        "points on the map do not mean overlapping clusters.",
        icon=":material/scatter_plot:",
    )


def render(data):

    render_preprocessing(data)
    render_candidates(data)

    left, right = st.columns(2)

    with left:
        render_sizes(data)

    with right:
        render_stability(data)

    render_choice(data)
    render_final(data)
    render_pca(data)

    sensitivity = data.cluster_sensitivity.iloc[0]
    st.caption(
        f":material/tune: Sensitivity: without the "
        f"{sensitivity['Excluded_Customers']:,.0f} highest-spending customers, "
        f"a refitted solution agrees with the original at ARI "
        f"{sensitivity['Adjusted_Rand_Index']:.3f}. See Sensitivity & "
        "Limitations."
    )

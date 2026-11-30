"""Native Streamlit navigation for all dashboard modules."""

import streamlit as st


def build_navigation():

    from views.customer_intelligence import render as customer_intelligence
    from views.data_quality import render as data_quality
    from views.marketing_strategy import render as marketing_strategy
    from views.methodology import render as methodology
    from views.model_evaluation import render as model_evaluation
    from views.overview import render as overview
    from views.predictive_intelligence import render as predictive_intelligence
    from views.purchase_analytics import render as purchase_analytics

    business = "BUSINESS INTELLIGENCE"
    research = "RESEARCH & VALIDATION"

    return st.navigation({

        business: [

            st.Page(
                overview,
                title="Executive Overview",
                icon=":material/dashboard:",
                default=True
            ),

            st.Page(
                purchase_analytics,
                title="Purchase Analytics",
                icon=":material/monitoring:",
                url_path="purchases"
            ),

            st.Page(
                customer_intelligence,
                title="Customer Intelligence",
                icon=":material/groups:",
                url_path="customers"
            ),

            st.Page(
                predictive_intelligence,
                title="Predictive Intelligence",
                icon=":material/psychology:",
                url_path="predictions"
            ),

            st.Page(
                marketing_strategy,
                title="Marketing Strategy",
                icon=":material/campaign:",
                url_path="marketing"
            )

        ],

        research: [

            st.Page(
                model_evaluation,
                title="Model Evaluation",
                icon=":material/science:",
                url_path="evaluation"
            ),

            st.Page(
                data_quality,
                title="Data Quality Center",
                icon=":material/database:",
                url_path="data-quality"
            ),

            st.Page(
                methodology,
                title="About & Methodology",
                icon=":material/menu_book:",
                url_path="methodology"
            )

        ]
    }, expanded=True)  # always list all eight pages, never "View more"

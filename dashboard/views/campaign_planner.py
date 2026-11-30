"""Interactive campaign planner: template, audience, review and exports."""

from datetime import date

import streamlit as st

from components.downloads import csv_download, text_download
from components.filters import range_inputs, reset_button, widget_key
from components.layout import empty_state, escape_markdown, section_header
from components.metrics import format_count, format_currency, metric_row
from components.review import matching_method
from components.tables import count_column, money_column
from services.campaign_service import (
    REVIEW_FLAG,
    SORT_OPTIONS,
    TEMPLATES,
    TEMPLATES_BY_NAME,
    AudienceFilters,
    audience_export,
    audience_summary,
    build_audience,
    campaign_brief,
    segment_facts,
    slug,
)
from services.cancellation_service import EXCEPTIONAL_LINE_VALUE
from services.customer_service import PRIORITY_ORDER, SEGMENTS
from services.filtering import range_errors


SCOPE = "cp"
DEFAULT_SORT = "Historical gross value"

TABLE_COLUMNS = [
    "CustomerID", "Segment", "Retention_Priority", "Recency", "Frequency",
    "Monetary", "LikelyCancelledValue", "Review",
]


def render_setup():
    """Template and campaign name. Not affected by Reset filters."""

    template_box, name_box = st.columns([1, 1.4])

    template = TEMPLATES_BY_NAME[template_box.selectbox(
        "Campaign template",
        [t.name for t in TEMPLATES],
        key="cp_template",
        persist_state="session",
    )]
    name = name_box.text_input(
        "Campaign name",
        placeholder=f"e.g. {template.name} – spring",
        max_chars=80,
        key="cp_name",
        persist_state="session",
    ).strip()

    return template, name or template.name


def render_filters(template):

    with st.container(border=True):
        st.markdown("**Target audience**")

        segment_box, priority_box = st.columns([2, 1.2])

        # The key includes the template, so a new template starts with its own
        # intended segment selected.
        segments = segment_box.multiselect(
            "Official segment membership",
            SEGMENTS,
            default=[template.segment],
            placeholder="Choose at least one segment",
            key=widget_key(SCOPE, f"segments_{template.key}"),
            persist_state="session",
        )
        priorities = priority_box.multiselect(
            "Retention priority (heuristic)", PRIORITY_ORDER,
            placeholder="All priorities",
            key=widget_key(SCOPE, "priorities"), persist_state="session",
        )

        recency_box, frequency_box, monetary_box = st.columns(3)
        recency = range_inputs(
            recency_box, SCOPE, "recency", "Recency (days)", 1
        )
        frequency = range_inputs(
            frequency_box, SCOPE, "frequency", "Frequency", 1
        )
        monetary = range_inputs(
            monetary_box, SCOPE, "monetary", "Monetary £", 100.0, "%.2f"
        )

        sort_box, order_box, limit_box, exclude_box, reset_box = st.columns(
            [1.6, 0.9, 1, 1.6, 1], vertical_alignment="bottom"
        )
        sort_label = sort_box.selectbox(
            "Sort eligible customers by", list(SORT_OPTIONS),
            key=widget_key(SCOPE, "sort"), persist_state="session",
        )
        ascending = order_box.toggle(
            "Ascending", key=widget_key(SCOPE, "ascending"),
            persist_state="session",
        )
        limit = limit_box.number_input(
            "Audience size limit", min_value=1, value=None, step=50,
            placeholder="No limit",
            help="Keeps the first customers in the chosen sort order.",
            key=widget_key(SCOPE, "limit"), persist_state="session",
        )
        exclude = exclude_box.toggle(
            "Exclude review-flagged customers",
            help=(
                "Leaves out customers with a purchase line of "
                f"{format_currency(EXCEPTIONAL_LINE_VALUE)} or more that has a "
                "likely matching cancellation. Their official segment does "
                "not change."
            ),
            key=widget_key(SCOPE, "exclude"), persist_state="session",
        )

        filters = AudienceFilters(
            segments=tuple(segments),
            priorities=tuple(priorities),
            recency=recency,
            frequency=frequency,
            monetary=monetary,
            exclude_flagged=exclude,
            limit=None if limit is None else int(limit),
            sort_column=SORT_OPTIONS[sort_label],
            ascending=ascending,
        )

        default = AudienceFilters(
            segments=(template.segment,), sort_column="Monetary"
        )

        with reset_box:
            reset_button(SCOPE, changed=filters != default)

    return filters


def render_summary(stats):

    def median(key, pattern):
        value = stats[key]
        return "—" if value is None else pattern.format(value)

    metric_row(
        [
            dict(
                label="Audience Size",
                value=format_count(stats["customers"]),
                description=(
                    f"{stats['share_of_members']:.2f}% of the "
                    f"{stats['segment_members']:,} official members of the "
                    "selected segment(s)."
                ),
                icon=":material/group:",
            ),
            dict(
                label="Share of All Customers",
                value=f"{stats['share_of_population']:.2f}%",
                description=(
                    f"Denominator: all {stats['population']:,} purchasing "
                    "customers."
                ),
                icon=":material/pie_chart:",
            ),
            dict(
                label="Historical Gross Value",
                value=format_currency(stats["value"]),
                description=(
                    f"{stats['share_of_value']:.2f}% of all historical gross "
                    "purchase value. Not revenue, profit or a forecast."
                ),
                icon=":material/payments:",
            ),
            dict(
                label="Flagged for Review",
                value=format_count(stats["flagged"]),
                description=(
                    "Audience customers with an exceptional likely-cancelled "
                    "purchase."
                ),
                icon=":material/flag:",
            ),
        ],
    )

    metric_row(
        [
            dict(label="Median Recency",
                 value=median("median_recency", "{:,.1f} days")),
            dict(label="Median Frequency",
                 value=median("median_frequency", "{:,.1f} invoices")),
            dict(label="Median Monetary",
                 value=median("median_monetary", "£{:,.2f}")),
        ],
        per_row=3,
    )

    st.caption(
        f"Audience: {stats['share_of_population']:.2f}% of all customers "
        f"(denominator {stats['population']:,}) and "
        f"{stats['share_of_members']:.2f}% of the selected segment members "
        f"(denominator {stats['segment_members']:,})."
    )


def render_notices(template, filters, stats, summary):

    extra = [segment for segment in filters.segments
             if segment != template.segment]

    if extra:
        intended = segment_facts(summary, template.segment)["objective"]
        others = "; ".join(
            f"{segment} (official objective: "
            f"{segment_facts(summary, segment)['objective']})"
            for segment in extra
        )
        st.warning(
            f"**Audience outside the recommended segment.** {template.name} "
            f"is designed for {template.segment} (objective: {intended}). "
            f"The selection also includes {others}, so "
            f"{stats['outside_template']:,} audience customer(s) may not match "
            "this campaign's objective. This is allowed for a deliberate "
            "custom audience; check that the message and offer suit them.",
            icon=":material/call_split:",
        )

    if stats["flagged"]:
        st.warning(
            f"**{stats['flagged']:,} audience customer(s) flagged for review.** "
            f"Each has a purchase line of "
            f"{format_currency(EXCEPTIONAL_LINE_VALUE)} or more with a *likely* "
            "matching cancellation. A likely match is inferred, not a "
            "confirmed cancellation. Their segment and value still include "
            "those lines, so they may look more valuable than they are. Review "
            "them, or switch on the exclusion.",
            icon=":material/flag:",
        )
    elif filters.exclude_flagged and stats["flagged_excluded"]:
        st.info(
            f"{stats['flagged_excluded']:,} review-flagged customer(s) were "
            "left out of the audience. They remain members of their official "
            "segment.",
            icon=":material/filter_alt:",
        )


def render_audience_table(audience):

    table = audience.selected.assign(
        Review=audience.selected["ReviewFlag"].map(
            {True: REVIEW_FLAG, False: ""}
        )
    )[TABLE_COLUMNS]

    st.dataframe(
        table,
        hide_index=True,
        height=420,
        column_config={
            "CustomerID": "Customer ID",
            "Segment": "Official segment",
            "Retention_Priority": "Priority (heuristic)",
            "Recency": count_column("Recency (days)"),
            "Frequency": count_column("Frequency (invoices)"),
            "Monetary": money_column("Monetary (gross)"),
            "LikelyCancelledValue": money_column(
                "With likely cancellation match"
            ),
            "Review": st.column_config.TextColumn("Review flag", width="medium"),
        },
    )


def render(data):

    section_header(
        "Campaign Planner",
        "Choose a template, then refine its audience. Segment membership is "
        "the official assignment and never changes here; audience eligibility "
        "is the result of your settings.",
    )

    template, campaign_name = render_setup()
    filters = render_filters(template)

    errors = range_errors({
        "Recency": filters.recency,
        "Frequency": filters.frequency,
        "Monetary": filters.monetary,
    })

    if errors:
        for message in errors:
            st.error(message, icon=":material/error:")
        return

    if not filters.segments:
        empty_state("Select at least one official segment to build an audience.")
        return

    audience = build_audience(data.customers, data.flags, filters)
    stats = audience_summary(audience, data.customers, template.segment)

    section_header(
        f"Audience: {escape_markdown(campaign_name)}",
        "Historical figures up to the end of the data. RFM values cover the "
        "full observation period.",
    )
    render_summary(stats)
    render_notices(template, filters, stats, data.summary)

    with st.expander("How the audience was selected", icon=":material/filter_list:"):
        st.dataframe(
            audience.funnel(),
            hide_index=True,
            column_config={"Customers": count_column("Customers")},
        )
        st.caption(
            "Steps are applied in this order. The size limit keeps the first "
            "customers in the chosen sort order."
        )

    matching_method()

    if audience.selected.empty:
        empty_state(
            "No customers meet these settings. Widen the filters or use Reset "
            "filters."
        )
        return

    render_audience_table(audience)

    section_header(
        "Exports",
        "The audience file has no contact details because the data contains "
        "none. Nothing is sent from this dashboard.",
    )

    stem = f"retailiq_campaign_{slug(campaign_name)}"

    csv_download(
        "Campaign audience",
        audience_export(audience, template, campaign_name),
        f"{stem}_audience.csv",
        key="cp_export_audience",
    )
    text_download(
        "Campaign brief (Markdown)",
        lambda: campaign_brief(
            campaign_name, template, filters, data.summary, stats,
            data.window[1], date.today(),
        ),
        f"{stem}_brief.md",
        key="cp_export_brief",
    )

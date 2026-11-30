"""Campaign templates and audience selection for the Marketing Strategy page.

Pure pandas functions. They read the official segment assignments and never
change them: a campaign *audience* is a selection made from the official
*segment membership*, refined by the planner's filters.

Everything here is a proposal for planning. Nothing is sent, no contact details
exist in the data, and no campaign outcome, response rate, ROI, profit, churn
probability or lifetime value is estimated.

RFM values are the full-period values used for segmentation (recency measured
on 10 Dec 2011). They describe behaviour up to the end of the data, not today.
"""

import re
from dataclasses import dataclass

import pandas as pd

from services.cancellation_service import EXCEPTIONAL_LINE_VALUE
from services.customer_service import review_candidates
from services.filtering import within


# Suggested evaluation indicators. Definitions only: no campaign has been run,
# so none of them has a measured value.

INDICATORS = {
    "Repeat purchase rate": (
        "Audience customers with at least one new purchase invoice in the "
        "measurement window, divided by all audience customers."
    ),
    "Average order value": (
        "Gross purchase value of the audience in the measurement window "
        "divided by its number of purchase invoices."
    ),
    "Purchase frequency": (
        "Purchase invoices in the measurement window per audience customer."
    ),
    "Product breadth": (
        "Distinct products bought per purchasing audience customer in the "
        "measurement window."
    ),
    "Next-purchase conversion": (
        "Audience customers whose next purchase falls within the stated number "
        "of days after contact, divided by all audience customers."
    ),
    "Time to next purchase": (
        "Median days between contact and the next purchase, among customers "
        "who purchased."
    ),
    "Reactivation rate": (
        "Previously inactive audience customers who purchase in the "
        "measurement window, divided by all audience customers."
    ),
    "Value per reactivated customer": (
        "Gross purchase value in the measurement window divided by the number "
        "of reactivated customers."
    ),
    "Incremental difference vs. control": (
        "The same indicator for contacted customers minus a randomly held-out, "
        "uncontacted control group. Without a control group a change cannot be "
        "attributed to the campaign."
    ),
}


@dataclass(frozen=True)
class CampaignTemplate:
    """A proposed campaign for one official segment.

    The objective and the first action come from the segmentation analysis
    (``segment_summary.csv``); channels, further actions and indicators are
    general planning guidance written for this dashboard.
    """

    key: str
    name: str
    segment: str
    goal: str
    channels: tuple
    actions: tuple
    indicators: tuple
    icon: str = ":material/campaign:"


TEMPLATES = [
    CampaignTemplate(
        key="vip",
        name="VIP Retention Campaign",
        segment="High-Value Loyal Customers",
        goal=(
            "Keep the most valuable and most active customers buying, and "
            "learn what they value."
        ),
        channels=(
            "Personal account-manager contact",
            "Personalised email",
            "Priority customer-service line",
        ),
        actions=(
            "Early access to new product ranges",
            "Personalised recommendations based on past purchases",
            "Invitation-only offers instead of broad discounts",
            "Ask for feedback on range and service",
        ),
        indicators=(
            "Repeat purchase rate",
            "Average order value",
            "Purchase frequency",
            "Incremental difference vs. control",
        ),
        icon=":material/workspace_premium:",
    ),
    CampaignTemplate(
        key="growth",
        name="Customer Growth Campaign",
        segment="Established Repeat Customers",
        goal=(
            "Increase the value of customers who already buy repeatedly, "
            "through loyalty and cross-selling."
        ),
        channels=(
            "Email newsletter with recommendations",
            "Loyalty programme communications",
            "Website personalisation",
        ),
        actions=(
            "Tiered loyalty rewards",
            "Cross-sell complementary products",
            "Bundles of frequently combined items",
            "Order-volume incentives",
        ),
        indicators=(
            "Average order value",
            "Product breadth",
            "Purchase frequency",
            "Incremental difference vs. control",
        ),
        icon=":material/trending_up:",
    ),
    CampaignTemplate(
        key="next",
        name="Next Purchase Campaign",
        segment="Recent Low-Value Customers",
        goal=(
            "Turn recent customers with few purchases into repeat customers."
        ),
        channels=(
            "Follow-up email series after an order",
            "On-site product recommendations",
            "Time-limited next-order incentive",
        ),
        actions=(
            "Second-order incentive with a clear end date",
            "Product discovery content for the categories already bought",
            "Reminder timed after the typical reorder gap",
            "Simple onboarding information about the range",
        ),
        indicators=(
            "Next-purchase conversion",
            "Time to next purchase",
            "Average order value",
            "Incremental difference vs. control",
        ),
        icon=":material/shopping_cart_checkout:",
    ),
    CampaignTemplate(
        key="winback",
        name="Win-Back Campaign",
        segment="Inactive Low-Value Customers",
        goal=(
            "Test, at low cost, whether customers who have not bought for a "
            "long time can be reactivated."
        ),
        channels=(
            "Low-cost email",
            "Retargeting only where consent exists",
        ),
        actions=(
            "Start with a small test group before any wider send",
            "\"We miss you\" message with a modest offer",
            "Short survey on why purchasing stopped",
            "Stop contacting customers who do not respond",
        ),
        indicators=(
            "Reactivation rate",
            "Value per reactivated customer",
            "Incremental difference vs. control",
        ),
        icon=":material/replay:",
    ),
]

TEMPLATES_BY_NAME = {template.name: template for template in TEMPLATES}

SORT_OPTIONS = {
    "Historical gross value": "Monetary",
    "Recency (days)": "Recency",
    "Frequency (invoices)": "Frequency",
    "Customer ID": "CustomerID",
}

REVIEW_FLAG = "Exceptional likely-cancelled purchase"


def template_for_segment(segment):

    return next(t for t in TEMPLATES if t.segment == segment)


def segment_facts(summary, segment):
    """Official figures of one segment, read from ``segment_summary.csv``."""

    row = summary.set_index("Segment").loc[segment]

    return {
        "customers": int(row["Customers"]),
        "customer_share": float(row["Customer_Share"]),
        "value": float(row["Total_Monetary"]),
        "value_share": float(row["Monetary_Share"]),
        "median_recency": float(row["Recency_Median"]),
        "median_frequency": float(row["Frequency_Median"]),
        "median_monetary": float(row["Monetary_Median"]),
        "priority": row["Retention_Priority"],
        "objective": row["Marketing_Objective"],
        "action": row["Marketing_Action"],
    }


def rationale(template, summary):
    """Why the segment suits the template, stated with its official figures."""

    facts = segment_facts(summary, template.segment)
    invoices = facts["median_frequency"]

    profile = (
        f"The middle customer last bought {facts['median_recency']:,.0f} days "
        f"before the end of the data, on {invoices:,.0f} "
        f"{'invoice' if invoices == 1 else 'invoices'}, for "
        f"£{facts['median_monetary']:,.2f} in total."
    )
    size = (
        f"The segment holds {facts['customers']:,} customers "
        f"({facts['customer_share']:.1f}% of all customers) and "
        f"{facts['value_share']:.1f}% of historical gross purchase value."
    )
    reasons = {
        "vip": "It contributes the largest share of value, so it has the most "
               "value at stake. Retention, not acquisition, is the aim.",
        "growth": "These customers already return, which makes them the "
                  "natural group for loyalty and cross-selling.",
        "next": "They bought recently but rarely, so the next purchase is the "
                "step that turns them into repeat customers.",
        "winback": "Their value share is small compared with their number, so "
                   "a low-cost test is proportionate before any larger effort.",
    }

    return f"{size} {profile} {reasons[template.key]}"


# Audience selection


@dataclass(frozen=True)
class AudienceFilters:
    """Planner settings. ``None`` bounds and an empty priority tuple are open."""

    segments: tuple = ()
    priorities: tuple = ()
    recency: tuple = (None, None)
    frequency: tuple = (None, None)
    monetary: tuple = (None, None)
    exclude_flagged: bool = False
    limit: int | None = None
    sort_column: str = "Monetary"
    ascending: bool = False


def review_flags(customers, pairs, threshold=EXCEPTIONAL_LINE_VALUE):
    """Per customer: value on all likely-cancelled lines and the review flag.

    The flag marks customers with at least one likely-cancelled purchase line
    of ``threshold`` or more. It is for review only and never changes a
    segment assignment.
    """

    likely = pairs.groupby("CustomerID")["Value"].sum()
    flagged = set(review_candidates(customers, pairs, threshold)["CustomerID"])

    return pd.DataFrame({
        "CustomerID": customers["CustomerID"].to_numpy(),
        "LikelyCancelledValue": (
            customers["CustomerID"].map(likely).fillna(0.0).to_numpy()
        ),
        "ReviewFlag": customers["CustomerID"].isin(flagged).to_numpy(),
    }, index=customers.index)


def _sorted(table, column, ascending):

    if column == "CustomerID":
        return table.sort_values(column, ascending=ascending)

    return table.sort_values(
        [column, "CustomerID"], ascending=[ascending, True]
    )


@dataclass
class Audience:
    """Every stage of the selection, so each count can be explained."""

    members: pd.DataFrame     # official members of the selected segments
    refined: pd.DataFrame     # after RFM and priority filters
    eligible: pd.DataFrame    # after the optional review exclusion, sorted
    selected: pd.DataFrame    # after the optional size limit

    def funnel(self):

        return pd.DataFrame({
            "Stage": [
                "Official members of the selected segment(s)",
                "After RFM and priority filters",
                "After the optional review exclusion",
                "Campaign audience (after the optional size limit)",
            ],
            "Customers": [
                len(self.members), len(self.refined), len(self.eligible),
                len(self.selected),
            ],
        })


def build_audience(customers, flags, filters):
    """Apply the planner settings in a fixed, documented order.

    1. official segment membership, 2. RFM and priority filters,
    3. optional exclusion of review-flagged customers, 4. sort, 5. limit.
    """

    table = customers.join(flags[["LikelyCancelledValue", "ReviewFlag"]])

    members = table[table["Segment"].isin(filters.segments)]

    mask = (
        within(members["Recency"], filters.recency)
        & within(members["Frequency"], filters.frequency)
        & within(members["Monetary"], filters.monetary)
    )

    if filters.priorities:
        mask &= members["Retention_Priority"].isin(filters.priorities)

    refined = members[mask]
    eligible = refined[~refined["ReviewFlag"]] if filters.exclude_flagged \
        else refined
    eligible = _sorted(eligible, filters.sort_column, filters.ascending)
    selected = eligible if filters.limit is None else eligible.head(filters.limit)

    return Audience(members, refined, eligible, selected)


def _percent(part, whole):

    return part / whole * 100 if whole else 0.0


def audience_summary(audience, everyone, template_segment=None):
    """Audience figures with explicit denominators.

    Medians are ``None`` for an empty audience rather than an invented zero.
    ``outside_template`` counts audience customers who are not official
    members of the template's intended segment.
    """

    selected = audience.selected
    value = float(selected["Monetary"].sum())

    def median(column):
        return float(selected[column].median()) if len(selected) else None

    return {
        "customers": len(selected),
        "population": len(everyone),
        "share_of_population": _percent(len(selected), len(everyone)),
        "segment_members": len(audience.members),
        "share_of_members": _percent(len(selected), len(audience.members)),
        "value": value,
        "share_of_value": _percent(value, everyone["Monetary"].sum()),
        "median_recency": median("Recency"),
        "median_frequency": median("Frequency"),
        "median_monetary": median("Monetary"),
        "flagged": int(selected["ReviewFlag"].sum()),
        "flagged_excluded": len(audience.refined) - len(audience.eligible),
        "outside_template": (
            int((selected["Segment"] != template_segment).sum())
            if template_segment else 0
        ),
    }


# Exports

AUDIENCE_COLUMNS = {
    "CustomerID": "CustomerID",
    "Segment": "Segment_Official",
    "Retention_Priority": "RetentionPriority_Heuristic",
    "Recency": "Recency_FullPeriodDays",
    "Frequency": "Frequency_FullPeriodInvoices",
    "Monetary": "Monetary_FullPeriodGrossGBP",
    "LikelyCancelledValue": "LikelyCancelledPurchaseValueGBP",
    "ReviewFlag": "ReviewFlag_ExceptionalLikelyCancellation",
}


def audience_export(audience, template, campaign_name):
    """Audience rows for planning. There are no contact details in the data."""

    table = audience.selected[list(AUDIENCE_COLUMNS)].rename(
        columns=AUDIENCE_COLUMNS
    )
    table.insert(0, "CampaignName", campaign_name)
    table.insert(1, "CampaignTemplate", template.name)
    table.insert(2, "Status", "Proposed - not sent")

    return table.reset_index(drop=True)


def slug(text):
    """File-name-safe version of a campaign name."""

    cleaned = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")

    return cleaned[:60] or "campaign"


def _number(value):

    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,.2f}"


def _range_text(label, bounds, unit=""):

    low, high = bounds

    if low is None and high is None:
        return None
    if low is None:
        return f"{label} at most {_number(high)}{unit}"
    if high is None:
        return f"{label} at least {_number(low)}{unit}"

    return f"{label} {_number(low)}–{_number(high)}{unit}"


def filter_description(filters):
    """Plain-English list of the planner settings."""

    rules = [
        _range_text("Recency", filters.recency, " days"),
        _range_text("Frequency", filters.frequency, " invoices"),
        _range_text("Monetary £", filters.monetary),
    ]
    rules = [rule for rule in rules if rule]

    if filters.priorities:
        rules.append("Retention priority: " + ", ".join(filters.priorities))

    rules.append(
        "Customers with exceptional likely-cancelled purchases excluded"
        if filters.exclude_flagged
        else "Customers with exceptional likely-cancelled purchases kept "
             "(flagged)"
    )

    sort_label = next(
        label for label, column in SORT_OPTIONS.items()
        if column == filters.sort_column
    )
    rules.append(
        f"Sorted by {sort_label.lower()}, "
        f"{'ascending' if filters.ascending else 'descending'}"
    )

    if filters.limit is not None:
        rules.append(f"Limited to the first {filters.limit:,} customers")

    return rules


def campaign_brief(campaign_name, template, filters, summary, audience_stats,
                   window_end, prepared_on):
    """A Markdown campaign brief built only from the selection and exports."""

    facts = segment_facts(summary, template.segment)

    def median(key, pattern):
        value = audience_stats[key]
        return "not available (empty audience)" if value is None \
            else pattern.format(value)

    lines = [
        f"# Campaign brief: {campaign_name}",
        "",
        f"Prepared with RetailIQ on {prepared_on:%d %B %Y}. **Status: "
        "proposed, not sent.**",
        "",
        "## Template",
        "",
        f"- **Template:** {template.name}",
        f"- **Intended segment:** {template.segment}",
        f"- **Official segment objective:** {facts['objective']}",
        f"- **Official suggested action:** {facts['action']}",
        f"- **Heuristic retention priority:** {facts['priority']}",
        f"- **Campaign goal:** {template.goal}",
        "",
        "## Audience definition",
        "",
        "- **Segments (official membership):** "
        + ", ".join(filters.segments),
        *[f"- {rule}" for rule in filter_description(filters)],
        "",
        "## Audience figures (historical data up to "
        f"{window_end:%d %B %Y})",
        "",
        f"- **Customers in audience:** {audience_stats['customers']:,}",
        f"- **Share of all {audience_stats['population']:,} purchasing "
        f"customers:** {audience_stats['share_of_population']:.2f}%",
        f"- **Share of the {audience_stats['segment_members']:,} official "
        f"members of the selected segment(s):** "
        f"{audience_stats['share_of_members']:.2f}%",
        f"- **Historical gross purchase value:** "
        f"£{audience_stats['value']:,.2f} "
        f"({audience_stats['share_of_value']:.2f}% of all gross purchase "
        "value)",
        f"- **Median recency:** {median('median_recency', '{:,.1f} days')}",
        f"- **Median frequency:** "
        f"{median('median_frequency', '{:,.1f} invoices')}",
        f"- **Median monetary:** {median('median_monetary', '£{:,.2f}')}",
        f"- **Customers flagged for review in the audience:** "
        f"{audience_stats['flagged']:,}",
        f"- **Flagged customers excluded by the planner:** "
        f"{audience_stats['flagged_excluded']:,}",
        f"- **Customers outside the intended segment:** "
        f"{audience_stats['outside_template']:,}"
        + (" (custom audience: check that the campaign objective suits them)"
           if audience_stats["outside_template"] else ""),
        "",
        "## Suggested channels",
        "",
        *[f"- {channel}" for channel in template.channels],
        "",
        "## Suggested actions",
        "",
        f"- {facts['action']} (from the segmentation analysis)",
        *[f"- {action}" for action in template.actions],
        "",
        "## Suggested success indicators (not measured)",
        "",
        *[f"- **{name}:** {INDICATORS[name]}" for name in template.indicators],
        "",
        "Measure these only after a campaign has run, over a stated "
        "measurement window, against a randomly held-out control group.",
        "",
        "## Why this segment",
        "",
        rationale(template, summary),
        "",
        "## Important limitations",
        "",
        "- This is a proposed strategy, not a proven or measured outcome.",
        "- No response rate, ROI, profit, churn probability or lifetime value "
        "has been estimated.",
        "- The data contains no contact details or marketing consent; check "
        "both before any contact.",
        "- Values are historical gross purchase value, not net revenue or "
        "profit. Returns and cancellations are not subtracted.",
        "- RFM values describe behaviour up to the end of the data. Recompute "
        "them on current data before a real campaign.",
        "- Review flags are inferred cancellation matches, not confirmed "
        "returns. They never change segment membership.",
        "",
    ]

    return "\n".join(lines)

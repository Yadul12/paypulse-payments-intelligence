"""
PayPulse – Digital Payments & Transaction Intelligence
Main Streamlit multipage entrypoint using modern st.navigation + st.Page.
"""

from __future__ import annotations

import datetime as dt

import streamlit as st

from app_utils import get_core_data


st.set_page_config(
    page_icon=":material/monitoring:",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Load cached dimension metadata once for filter defaults
core = get_core_data()
enriched_all = core["enriched"]
min_date = enriched_all["transaction_timestamp"].min().date()
max_date = enriched_all["transaction_timestamp"].max().date()
max_amt = float(enriched_all["amount"].max())

ALL_CATEGORIES = sorted(enriched_all["merchant_category"].dropna().unique().tolist())
ALL_TIERS = ["Enterprise", "Mid-Market", "Small Business"]
ALL_METHODS = sorted(enriched_all["method_name"].dropna().unique().tolist())
ALL_STATUSES = ["SUCCESS", "FAILED", "REVERSED", "PENDING"]
ALL_CHANNELS = sorted(enriched_all["channel"].dropna().unique().tolist())
ALL_SEGMENTS = sorted(enriched_all["customer_segment"].dropna().unique().tolist())
TOP_MERCHANTS = (
    enriched_all.groupby(["merchant_id", "merchant_name"])["amount"]
    .sum()
    .sort_values(ascending=False)
    .head(100)
    .reset_index()
)
MERCHANT_OPTIONS = dict(zip(TOP_MERCHANTS["merchant_id"], TOP_MERCHANTS["merchant_name"]))


def init_filter_state() -> None:
    defaults = {
        "flt_date_range": (min_date, max_date),
        "flt_categories": [],
        "flt_merchant_tiers": [],
        "flt_merchants": [],
        "flt_payment_methods": [],
        "flt_statuses": [],
        "flt_amount_range": (0.0, float(round(max_amt + 1.0, 0))),
        "flt_channels": [],
        "flt_segments": [],
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def reset_filters() -> None:
    st.session_state.flt_date_range = (min_date, max_date)
    st.session_state.flt_categories = []
    st.session_state.flt_merchant_tiers = []
    st.session_state.flt_merchants = []
    st.session_state.flt_payment_methods = []
    st.session_state.flt_statuses = []
    st.session_state.flt_amount_range = (0.0, float(round(max_amt + 1.0, 0)))
    st.session_state.flt_channels = []
    st.session_state.flt_segments = []


init_filter_state()

# Define 9 structured analytical pages via st.navigation
page = st.navigation(
    {
        "Core intelligence": [
            st.Page(
                "app_pages/01_executive_overview.py",
                title="Executive overview",
                icon=":material/dashboard:",
                default=True,
                help="High-level payments health: TPV, success/failure/reversal/refund KPIs, monthly trajectory, and executive summary.",
            ),
            st.Page(
                "app_pages/02_transaction_performance.py",
                title="Transaction performance",
                icon=":material/payments:",
                help="Volume, value brackets, channel/device mix, processing fees, and gateway provider throughput.",
            ),
            st.Page(
                "app_pages/03_success_failure.py",
                title="Payment success & failure",
                icon=":material/gpp_bad:",
                help="Payment rail reliability comparison, failure reason Pareto, hourly failure spikes, and retry recovery.",
            ),
        ],
        "Entities & leakage": [
            st.Page(
                "app_pages/04_merchant_performance.py",
                title="Merchant performance",
                icon=":material/storefront:",
                help="Merchant leaderboards, Pareto value concentration, category breakdown, and legacy gateway failure exposure.",
            ),
            st.Page(
                "app_pages/05_customer_behaviour.py",
                title="Customer behaviour",
                icon=":material/group:",
                help="Customer segments, repeat purchase frequency, RFM value tiers, and regional spend distribution.",
            ),
            st.Page(
                "app_pages/06_refunds_reversals.py",
                title="Refund & reversal analysis",
                icon=":material/currency_exchange:",
                help="Financial leakage waterfall, full vs partial refunds, turnaround SLAs, and technical reversals.",
            ),
        ],
        "Monitoring & strategy": [
            st.Page(
                "app_pages/07_anomaly_monitoring.py",
                title="Anomaly monitoring",
                icon=":material/troubleshoot:",
                help="Interpretable statistical anomaly triage (IQR, Z-score, rolling baselines, velocity bursts, repeated failures). Not confirmed fraud.",
            ),
            st.Page(
                "app_pages/08_time_series.py",
                title="Time-series analysis",
                icon=":material/show_chart:",
                help="Daily, weekly, and monthly trends, rolling 7d/30d averages, hourly heatmaps, and Sept 14-15 outage forensics.",
            ),
            st.Page(
                "app_pages/09_recommendations.py",
                title="Business recommendations",
                icon=":material/lightbulb:",
                help="14 evidence-based fintech insights with quantified impact, operational actions, and target monitoring KPIs.",
            ),
        ],
    },
    position="sidebar",
)

# Shared global sidebar filter panel
with st.sidebar:
    st.markdown("### :material/monitoring: PayPulse Controls")
    st.caption("100% synthetic dataset · 12 months · 150k txns")
    st.divider()

    st.date_input(
        "Transaction date range",
        min_value=min_date,
        max_value=max_date,
        key="flt_date_range",
    )

    st.pills(
        "Transaction status",
        options=ALL_STATUSES,
        selection_mode="multi",
        key="flt_statuses",
    )

    st.multiselect(
        "Payment methods",
        options=ALL_METHODS,
        placeholder="All payment methods",
        key="flt_payment_methods",
    )

    st.multiselect(
        "Merchant categories",
        options=ALL_CATEGORIES,
        placeholder="All categories",
        key="flt_categories",
    )

    st.pills(
        "Merchant tier",
        options=ALL_TIERS,
        selection_mode="multi",
        key="flt_merchant_tiers",
    )

    st.multiselect(
        "Specific top merchants",
        options=list(MERCHANT_OPTIONS.keys()),
        format_func=lambda mid: f"{mid} · {MERCHANT_OPTIONS.get(mid, mid)}",
        placeholder="All 1,000 merchants",
        key="flt_merchants",
    )

    st.slider(
        "Transaction amount range (USD)",
        min_value=0.0,
        max_value=float(round(max_amt + 1.0, 0)),
        step=10.0,
        format="$%.0f",
        key="flt_amount_range",
    )

    with st.expander("Additional filters", icon=":material/tune:"):
        st.multiselect(
            "Channels",
            options=ALL_CHANNELS,
            placeholder="All channels",
            key="flt_channels",
        )
        st.multiselect(
            "Customer segments",
            options=ALL_SEGMENTS,
            placeholder="All customer segments",
            key="flt_segments",
        )

    st.button(
        "Reset all filters",
        icon=":material/restart_alt:",
        on_click=reset_filters,
        width="stretch",
    )

# Shared top header rendered before current page script
with st.container(horizontal=True, vertical_alignment="center"):
    st.title(page.title, icon=page.icon, anchor=False)
    st.badge("Synthetic Dataset", icon=":material/science:", color="blue")

page.run()

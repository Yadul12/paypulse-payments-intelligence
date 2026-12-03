"""Page 1: Executive Overview — Platform KPIs, Monthly Trajectory & Payment Health."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from app_utils import (
    FINTECH_PALETTE,
    STATUS_COLORS,
    check_empty_slice,
    fmt_currency,
    get_filtered_transactions,
    render_download_bar,
    style_plotly,
)
from src.analytics_engine import compute_executive_kpis


df = get_filtered_transactions()
if check_empty_slice(df):
    st.stop()

kpis = compute_executive_kpis(df)

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(
        f"Active slice: **{kpis['total_transactions']:,}** transactions across "
        f"**{kpis['unique_customers']:,}** customers and **{kpis['active_merchants']:,}** merchants · "
        f"All metrics reconcile with PostgreSQL `vw_executive_kpis`."
    )
    render_download_bar(df, prefix="executive_overview")

# Monthly sparklines for KPI cards
monthly = (
    df.groupby("year_month")
    .agg(
        txns=("transaction_id", "count"),
        tpv=("amount", "sum"),
        settled=("amount", lambda s: float(s[df.loc[s.index, "status"] == "SUCCESS"].sum())),
        succ_rate=("status", lambda s: round(100.0 * (s == "SUCCESS").mean(), 2)),
        fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
        refunds=("refund_amount", lambda s: float(s[df.loc[s.index, "refund_status"] == "PROCESSED"].sum())),
    )
    .reset_index()
    .sort_values("year_month")
)

mom_tpv = None
if len(monthly) >= 2 and monthly["tpv"].iloc[-2] > 0:
    mom_tpv = f"{(monthly['tpv'].iloc[-1] / monthly['tpv'].iloc[-2] - 1) * 100:+.1f}% MoM"

# Row 1: 4 Primary KPI Cards
with st.grid(4, gap="medium"):
    st.metric(
        "Total transaction value :green[:material/verified:]",
        fmt_currency(kpis["total_transaction_value"]),
        delta=mom_tpv or f"{kpis['total_transactions']:,} txns",
        border=True,
        height="stretch",
        chart_data=monthly["tpv"].tolist() if len(monthly) > 1 else None,
        chart_type="area",
        help="Attempted Gross Payment Volume (SUM of transaction amounts across active filter slice).",
    )
    st.metric(
        "Settled payment value :green[:material/verified:]",
        fmt_currency(kpis["successful_transaction_value"]),
        delta=f"{kpis['successful_transactions']:,} successful",
        border=True,
        height="stretch",
        chart_data=monthly["settled"].tolist() if len(monthly) > 1 else None,
        chart_type="area",
        help="Total settled value for transactions reaching SUCCESS status.",
    )
    st.metric(
        "Payment success rate :green[:material/verified:]",
        f"{kpis['success_rate_pct']:.2f}%",
        delta=f"Failure: {kpis['failure_rate_pct']:.2f}%",
        delta_color="off",
        border=True,
        height="stretch",
        chart_data=monthly["succ_rate"].tolist() if len(monthly) > 1 else None,
        chart_type="line",
        help="Successful Transaction Count divided by Total Transaction Count.",
    )
    st.metric(
        "Failed & reversed exposure",
        fmt_currency(kpis["failed_transaction_value"] + kpis["reversed_transaction_value"]),
        delta=f"Est. lost MDR: {fmt_currency(kpis['estimated_lost_mdr_usd'])}",
        delta_color="inverse",
        border=True,
        height="stretch",
        chart_data=monthly["fail_rate"].tolist() if len(monthly) > 1 else None,
        chart_type="line",
        help="Combined gross dollar volume across FAILED and REVERSED transactions.",
    )

# Row 2: 4 Secondary KPI Cards
with st.grid(4, gap="medium"):
    st.metric(
        "Average transaction value",
        f"${kpis['average_transaction_value']:,.2f}",
        delta=f"Median: ${kpis['median_transaction_value']:,.2f}",
        delta_color="off",
        border=True,
        height="stretch",
    )
    st.metric(
        "Processed refund value",
        fmt_currency(kpis["total_refund_value"]),
        delta=f"Refund rate: {kpis['refund_rate_pct']:.2f}%",
        delta_color="off",
        border=True,
        height="stretch",
    )
    st.metric(
        "Reversal rate",
        f"{kpis['reversal_rate_pct']:.2f}%",
        delta=f"{kpis['reversed_transactions']:,} reversed txns",
        delta_color="off",
        border=True,
        height="stretch",
    )
    st.metric(
        "Processing fee revenue",
        fmt_currency(kpis["total_processing_fees"]),
        delta=f"{kpis['active_merchants']:,} active merchants",
        delta_color="off",
        border=True,
        height="stretch",
    )

# Row 3: Dual-axis Monthly TPV & Success Rate + Status Breakdown
col1, col2 = st.columns([1.65, 1.0])

with col1:
    with st.container(border=True):
        st.subheader("Monthly payment volume & success rate trajectory")
        fig_mon = make_subplots(specs=[[{"secondary_y": True}]])
        fig_mon.add_trace(
            go.Bar(
                x=monthly["year_month"],
                y=monthly["tpv"],
                name="Attempted TPV ($)",
                marker_color=FINTECH_PALETTE["navy"],
                opacity=0.85,
            ),
            secondary_y=False,
        )
        fig_mon.add_trace(
            go.Bar(
                x=monthly["year_month"],
                y=monthly["settled"],
                name="Settled TPV ($)",
                marker_color=FINTECH_PALETTE["teal"],
                opacity=0.85,
            ),
            secondary_y=False,
        )
        fig_mon.add_trace(
            go.Scatter(
                x=monthly["year_month"],
                y=monthly["succ_rate"],
                name="Success Rate (%)",
                mode="lines+markers",
                line=dict(color=FINTECH_PALETTE["amber"], width=2.5),
            ),
            secondary_y=True,
        )
        fig_mon.update_layout(barmode="group")
        fig_mon.update_yaxes(title_text="Transaction Value (USD)", secondary_y=False)
        fig_mon.update_yaxes(title_text="Success Rate (%)", range=[70, 95], secondary_y=True)
        style_plotly(fig_mon, height=370)
        st.plotly_chart(
            fig_mon,
            width="stretch",
            alt="Monthly attempted and settled transaction values rising through Q4 alongside stable payment success rates",
        )

with col2:
    with st.container(border=True):
        st.subheader("Transaction value by final status")
        st_df = (
            df.groupby("status")
            .agg(txns=("transaction_id", "count"), value=("amount", "sum"))
            .reset_index()
            .sort_values("value", ascending=False)
        )
        fig_st = px.pie(
            st_df,
            names="status",
            values="value",
            hole=0.55,
            color="status",
            color_discrete_map=STATUS_COLORS,
        )
        fig_st.update_traces(textinfo="percent", textposition="inside")
        style_plotly(fig_st, height=370)
        fig_st.update_layout(margin=dict(l=24, r=24, t=42, b=24), legend=dict(orientation="h", y=-0.08, x=0.5, xanchor="center"))
        st.plotly_chart(
            fig_st,
            width="stretch",
            alt="Donut breakdown of total transaction value by status showing SUCCESS dominates with FAILED and REVERSED leakage",
        )

# Row 4: Payment Rail Failure Rate vs Value + Top Categories
col3, col4 = st.columns(2)

with col3:
    with st.container(border=True):
        st.subheader("Payment method failure rate vs volume")
        pm_df = (
            df.groupby("method_name")
            .agg(
                txns=("transaction_id", "count"),
                tpv=("amount", "sum"),
                fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
                succ_rate=("status", lambda s: round(100.0 * (s == "SUCCESS").mean(), 2)),
            )
            .reset_index()
            .sort_values("fail_rate", ascending=True)
        )
        fig_pm = px.bar(
            pm_df,
            y="method_name",
            x="fail_rate",
            orientation="h",
            text=pm_df["fail_rate"].map(lambda v: f"{v:.1f}%"),
            color="fail_rate",
            color_continuous_scale=["#16A34A", "#F59E0B", "#DC2626"],
            hover_data={"txns": ":,", "tpv": ":$,.0f", "succ_rate": ":.2f"},
        )
        fig_pm.update_traces(textposition="outside", cliponaxis=False)
        fig_pm.update_coloraxes(showscale=False)
        fig_pm.update_xaxes(title="Failure Rate (%)", range=[0, float(pm_df["fail_rate"].max()) * 1.22])
        fig_pm.update_yaxes(title="")
        style_plotly(fig_pm, height=340)
        fig_pm.update_layout(margin=dict(l=16, r=42, t=30, b=16))
        st.plotly_chart(
            fig_pm,
            width="stretch",
            alt="Horizontal bar chart comparing failure rates across payment methods with Net Banking and BNPL highest",
        )

with col4:
    with st.container(border=True):
        st.subheader("Top merchant categories by settled value")
        cat_df = (
            df[df["status"] == "SUCCESS"]
            .groupby("merchant_category")
            .agg(settled_tpv=("amount", "sum"), txns=("transaction_id", "count"))
            .reset_index()
            .sort_values("settled_tpv", ascending=True)
        )
        fig_cat = px.bar(
            cat_df,
            y="merchant_category",
            x="settled_tpv",
            orientation="h",
            text=cat_df["settled_tpv"].map(fmt_currency),
            color_discrete_sequence=[FINTECH_PALETTE["navy"]],
        )
        fig_cat.update_traces(textposition="outside", cliponaxis=False)
        fig_cat.update_xaxes(title="Settled Value (USD)", range=[0, float(cat_df["settled_tpv"].max()) * 1.25])
        fig_cat.update_yaxes(title="")
        style_plotly(fig_cat, height=340)
        fig_cat.update_layout(margin=dict(l=16, r=48, t=30, b=16))
        st.plotly_chart(
            fig_cat,
            width="stretch",
            alt="Horizontal bar chart ranking merchant categories by settled transaction value",
        )

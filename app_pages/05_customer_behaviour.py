"""Page 5: Customer Behaviour — Segments, Repeat Frequency, RFM & Regions."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from app_utils import (
    FINTECH_PALETTE,
    check_empty_slice,
    fmt_currency,
    get_filtered_transactions,
    render_download_bar,
    style_plotly,
)


df = get_filtered_transactions()
if check_empty_slice(df):
    st.stop()

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption("Explore customer value drivers, repeat transaction loyalty, RFM behavioral tiers, and regional adoption.")
    render_download_bar(df, prefix="customer_behaviour")

cust_agg = (
    df.groupby(["customer_id", "customer_segment", "customer_region"])
    .agg(
        txns=("transaction_id", "count"),
        succ_txns=("status", lambda s: int((s == "SUCCESS").sum())),
        total_spend=("amount", "sum"),
        last_ts=("transaction_timestamp", "max"),
    )
    .reset_index()
)
repeat_rate = 100.0 * (cust_agg["txns"] >= 2).mean() if len(cust_agg) else 0.0
avg_txns_cust = cust_agg["txns"].mean() if len(cust_agg) else 0.0
avg_spend_cust = cust_agg["total_spend"].mean() if len(cust_agg) else 0.0

with st.grid(4, gap="medium"):
    st.metric("Unique transacting customers", f"{len(cust_agg):,}", border=True, height="stretch")
    st.metric("Repeat customer rate (2+ txns)", f"{repeat_rate:.1f}%", border=True, height="stretch")
    st.metric("Avg txns / customer", f"{avg_txns_cust:.1f}", border=True, height="stretch")
    st.metric("Avg 12m spend / customer", fmt_currency(avg_spend_cust), border=True, height="stretch")

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.subheader("Total transaction value & ATV by customer segment")
        seg = (
            df.groupby("customer_segment")
            .agg(
                customers=("customer_id", "nunique"),
                txns=("transaction_id", "count"),
                tpv=("amount", "sum"),
                atv=("amount", "mean"),
                succ_rate=("status", lambda s: round(100.0 * (s == "SUCCESS").mean(), 2)),
            )
            .reset_index()
            .sort_values("tpv", ascending=False)
        )
        fig_seg = px.bar(
            seg,
            x="customer_segment",
            y="tpv",
            color="atv",
            text=seg["tpv"].map(fmt_currency),
            color_continuous_scale="Blues",
            hover_data={"customers": ":,", "txns": ":,", "atv": ":$,.2f", "succ_rate": ":.2f"},
        )
        fig_seg.update_traces(textposition="outside")
        fig_seg.update_xaxes(title="")
        fig_seg.update_yaxes(title="Total Value (USD)")
        style_plotly(fig_seg, height=350)
        st.plotly_chart(
            fig_seg,
            width="stretch",
            alt="Bar chart of transaction value by customer segment colored by average ticket size",
        )

with col2:
    with st.container(border=True):
        st.subheader("Customer transaction frequency distribution")
        bins = [0, 1, 5, 15, 30, 10_000]
        labels = ["1 Txn", "2-5 Txns", "6-15 Txns", "16-30 Txns", "31+ Txns"]
        cust_agg["freq_bucket"] = pd.cut(cust_agg["txns"], bins=bins, labels=labels)
        fb = (
            cust_agg.groupby("freq_bucket", observed=False)
            .agg(customers=("customer_id", "count"), total_spend=("total_spend", "sum"))
            .reset_index()
        )
        fig_fb = px.bar(
            fb,
            x="freq_bucket",
            y="customers",
            text="customers",
            color_discrete_sequence=[FINTECH_PALETTE["violet"]],
            hover_data={"total_spend": ":$,.0f"},
        )
        fig_fb.update_traces(textposition="outside")
        fig_fb.update_xaxes(title="12-Month Transaction Frequency Bucket")
        fig_fb.update_yaxes(title="Customer Count")
        style_plotly(fig_fb, height=350)
        st.plotly_chart(
            fig_fb,
            width="stretch",
            alt="Distribution of active customers across five transaction frequency buckets",
        )

col3, col4 = st.columns(2)

with col3:
    with st.container(border=True):
        st.subheader("RFM behavioral tier breakdown (successful spend)")
        succ_cust = cust_agg[cust_agg["succ_txns"] > 0].copy()
        if len(succ_cust) >= 10:
            max_ts = df["transaction_timestamp"].max()
            succ_cust["recency_days"] = (max_ts - succ_cust["last_ts"]).dt.days
            succ_cust["r_q"] = pd.qcut(succ_cust["recency_days"].rank(method="first"), 5, labels=[5, 4, 3, 2, 1]).astype(int)
            succ_cust["f_q"] = pd.qcut(succ_cust["succ_txns"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
            succ_cust["m_q"] = pd.qcut(succ_cust["total_spend"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)

            def _rfm_tier(r):
                if r["r_q"] >= 4 and r["f_q"] >= 4 and r["m_q"] >= 4:
                    return "Champions"
                if r["r_q"] >= 3 and r["f_q"] >= 3:
                    return "Loyal Active"
                if r["r_q"] >= 4 and r["f_q"] <= 2:
                    return "Promising / Recent"
                if r["r_q"] <= 2 and r["f_q"] >= 3:
                    return "At-Risk High Value"
                return "Hibernating / Low Activity"

            succ_cust["rfm_segment"] = succ_cust.apply(_rfm_tier, axis=1)
            rfm_tbl = (
                succ_cust.groupby("rfm_segment")
                .agg(
                    customers=("customer_id", "count"),
                    avg_recency_d=("recency_days", "mean"),
                    avg_txns=("succ_txns", "mean"),
                    total_spend=("total_spend", "sum"),
                )
                .reset_index()
                .sort_values("total_spend", ascending=False)
            )
            st.dataframe(
                rfm_tbl,
                hide_index=True,
                width="stretch",
                column_config={
                    "rfm_segment": "RFM Segment",
                    "customers": st.column_config.NumberColumn("Customers", format="%d"),
                    "avg_recency_d": st.column_config.NumberColumn("Avg Recency (d)", format="%.1f"),
                    "avg_txns": st.column_config.NumberColumn("Avg Txns", format="%.1f"),
                    "total_spend": st.column_config.NumberColumn("Total Spend", format="$%,.0f"),
                },
                alt="RFM customer behavioral segmentation summary comparing customer count, recency, frequency, and spend",
            )
        else:
            st.info("Broaden filters to include at least 10 successful customers for quintile RFM segmentation.")

with col4:
    with st.container(border=True):
        st.subheader("Regional payment volume & average ticket")
        reg = (
            df.groupby("customer_region")
            .agg(
                customers=("customer_id", "nunique"),
                txns=("transaction_id", "count"),
                tpv=("amount", "sum"),
                atv=("amount", "mean"),
            )
            .reset_index()
            .sort_values("tpv", ascending=True)
        )
        fig_reg = px.bar(
            reg,
            y="customer_region",
            x="tpv",
            orientation="h",
            text=reg["tpv"].map(fmt_currency),
            color_discrete_sequence=[FINTECH_PALETTE["teal"]],
            hover_data={"customers": ":,", "atv": ":$,.2f"},
        )
        fig_reg.update_traces(textposition="outside", cliponaxis=False)
        fig_reg.update_xaxes(title="Total Value (USD)", range=[0, float(reg["tpv"].max()) * 1.24])
        fig_reg.update_yaxes(title="")
        style_plotly(fig_reg, height=320)
        fig_reg.update_layout(margin=dict(l=16, r=44, t=30, b=16))
        st.plotly_chart(
            fig_reg,
            width="stretch",
            alt="Horizontal bar chart showing total transaction value by customer region",
        )

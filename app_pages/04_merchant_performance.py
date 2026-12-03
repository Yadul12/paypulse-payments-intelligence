"""Page 4: Merchant Performance — Concentration Pareto, Leaderboards & Risk Scatter."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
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
    st.caption("Evaluate merchant TPV contribution, Pareto concentration risk, and high-failure remediation priorities.")
    render_download_bar(df, prefix="merchant_performance")

merch = (
    df.groupby(["merchant_id", "merchant_name", "merchant_category", "merchant_tier", "gateway_version", "mdr_rate_pct"])
    .agg(
        total_txns=("transaction_id", "count"),
        total_value=("amount", "sum"),
        settled_value=("amount", lambda s: float(s[df.loc[s.index, "status"] == "SUCCESS"].sum())),
        failed_txns=("status", lambda s: int((s == "FAILED").sum())),
        failed_value=("amount", lambda s: float(s[df.loc[s.index, "status"] == "FAILED"].sum())),
        refund_value=("refund_amount", lambda s: float(s[df.loc[s.index, "refund_status"] == "PROCESSED"].sum())),
    )
    .reset_index()
)
merch["failure_rate_pct"] = (100.0 * merch["failed_txns"] / merch["total_txns"]).round(2)
merch["success_rate_pct"] = (100.0 * (1 - merch["failed_txns"] / merch["total_txns"])).round(2)
merch["value_share_pct"] = (100.0 * merch["total_value"] / merch["total_value"].sum()).round(3)
merch_sorted = merch.sort_values("total_value", ascending=False).reset_index(drop=True)
merch_sorted["cum_value_share"] = (100.0 * merch_sorted["total_value"].cumsum() / merch_sorted["total_value"].sum()).round(2)
merch_sorted["merchant_pct"] = 100.0 * (np.arange(1, len(merch_sorted) + 1) / len(merch_sorted))

top5_n = max(1, int(len(merch_sorted) * 0.05))
top5_share = float(merch_sorted.head(top5_n)["value_share_pct"].sum())
high_fail_cnt = int(((merch["total_txns"] >= 50) & (merch["failure_rate_pct"] >= 20.0)).sum())

with st.grid(4, gap="medium"):
    st.metric("Active merchants", f"{len(merch):,}", border=True, height="stretch")
    st.metric("Top 5% TPV share", f"{top5_share:.1f}%", border=True, height="stretch")
    st.metric("Top merchant TPV", fmt_currency(float(merch_sorted["total_value"].iloc[0])), border=True, height="stretch")
    st.metric("High-failure merchants (>=20%)", f"{high_fail_cnt}", border=True, height="stretch")

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.subheader("Merchant concentration Pareto curve")
        fig_par = go.Figure()
        fig_par.add_trace(
            go.Scatter(
                x=merch_sorted["merchant_pct"],
                y=merch_sorted["cum_value_share"],
                mode="lines",
                name="Cumulative TPV Share",
                line=dict(color=FINTECH_PALETTE["navy"], width=3),
                fill="tozeroy",
                fillcolor="rgba(29, 78, 216, 0.12)",
            )
        )
        fig_par.add_trace(
            go.Scatter(
                x=[0, 100],
                y=[0, 100],
                mode="lines",
                name="Uniform Distribution",
                line=dict(color="#94A3B8", dash="dash"),
            )
        )
        fig_par.update_xaxes(title="Cumulative % of Merchants (Ranked by TPV)")
        fig_par.update_yaxes(title="Cumulative % of Total Value")
        style_plotly(fig_par, height=360)
        st.plotly_chart(
            fig_par,
            width="stretch",
            alt="Pareto Lorenz curve demonstrating heavy merchant value concentration in the top 5% of Enterprise accounts",
        )

with col2:
    with st.container(border=True):
        st.subheader("Merchant failure risk vs transaction volume (by SDK version)")
        scat_df = merch[merch["total_txns"] >= 20]
        if len(scat_df) == 0:
            scat_df = merch
        fig_sc = px.scatter(
            scat_df,
            x="total_txns",
            y="failure_rate_pct",
            size="total_value",
            color="gateway_version",
            hover_name="merchant_name",
            hover_data={"merchant_category": True, "failed_value": ":$,.0f"},
            color_discrete_map={
                "v3.2 Modern": FINTECH_PALETTE["emerald"],
                "v2.8 Standard": FINTECH_PALETTE["amber"],
                "v1.9 Legacy": FINTECH_PALETTE["coral"],
            },
        )
        fig_sc.update_xaxes(title="Transaction Count")
        fig_sc.update_yaxes(title="Failure Rate (%)")
        style_plotly(fig_sc, height=360)
        st.plotly_chart(
            fig_sc,
            width="stretch",
            alt="Scatter plot of merchant volume versus failure rate isolating high-failure v1.9 Legacy merchants",
        )

# Interactive Leaderboard Toggle
with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("Merchant operational leaderboard")
        board_view = st.segmented_control(
            "Leaderboard ranking",
            options=["Top 25 by TPV", "Top 25 High-Failure Remediation Targets"],
            default="Top 25 by TPV",
            required=True,
            label_visibility="collapsed",
        )
    if board_view == "Top 25 by TPV":
        show_df = merch_sorted.head(25)
    else:
        show_df = (
            merch[merch["total_txns"] >= 30]
            .sort_values(["failure_rate_pct", "failed_value"], ascending=[False, False])
            .head(25)
        )
    cols_show = [
        "merchant_id", "merchant_name", "merchant_category", "merchant_tier",
        "gateway_version", "total_txns", "total_value", "failed_value",
        "failure_rate_pct", "value_share_pct",
    ]
    st.dataframe(
        show_df[cols_show],
        hide_index=True,
        width="stretch",
        column_config={
            "merchant_id": "ID",
            "merchant_name": "Merchant",
            "merchant_category": "Category",
            "merchant_tier": "Tier",
            "gateway_version": "SDK Version",
            "total_txns": st.column_config.NumberColumn("Txns", format="%d"),
            "total_value": st.column_config.NumberColumn("Total TPV", format="$%,.0f"),
            "failed_value": st.column_config.NumberColumn("Failed Value", format="$%,.0f"),
            "failure_rate_pct": st.column_config.NumberColumn("Failure %", format="%.2f%%"),
            "value_share_pct": st.column_config.NumberColumn("TPV Share %", format="%.3f%%"),
        },
        alt="Interactive merchant leaderboard showing top revenue contributors or highest-failure remediation accounts",
    )

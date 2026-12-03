"""Page 2: Transaction Performance — Channels, Value Brackets, Gateways & Fee Economics."""

from __future__ import annotations

import numpy as np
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
from src.analytics_engine import compute_executive_kpis


df = get_filtered_transactions()
if check_empty_slice(df):
    st.stop()

kpis = compute_executive_kpis(df)

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption("Deep-dive into channel throughput, ticket-size distribution, gateway performance, and processing fee economics.")
    render_download_bar(df, prefix="transaction_performance")

with st.grid(4, gap="medium"):
    st.metric("Attempted volume", f"{kpis['total_transactions']:,}", border=True, height="stretch")
    st.metric("Average ticket (ATV)", f"${kpis['average_transaction_value']:,.2f}", border=True, height="stretch")
    st.metric("Median ticket (P50)", f"${kpis['median_transaction_value']:,.2f}", border=True, height="stretch")
    st.metric(
        "Avg attempts / txn",
        f"{df['attempt_count'].mean():.2f}",
        border=True,
        height="stretch",
    )

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.subheader("Ticket-size bracket distribution (volume vs value)")
        bins = [0, 25, 75, 200, 500, 1500, np.inf]
        labels = ["<$25", "$25-$75", "$75-$200", "$200-$500", "$500-$1.5K", "$1.5K+"]
        work = df.assign(bracket=pd.cut(df["amount"], bins=bins, labels=labels, right=False))
        brk = (
            work.groupby("bracket", observed=False)
            .agg(
                txns=("transaction_id", "count"),
                value=("amount", "sum"),
                fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2) if len(s) else 0.0),
            )
            .reset_index()
        )
        brk["vol_share"] = (100.0 * brk["txns"] / brk["txns"].sum()).round(1)
        brk["val_share"] = (100.0 * brk["value"] / brk["value"].sum()).round(1)
        brk_melt = brk.melt(
            id_vars=["bracket"],
            value_vars=["vol_share", "val_share"],
            var_name="metric",
            value_name="share_pct",
        )
        brk_melt["metric"] = brk_melt["metric"].map({"vol_share": "Volume Share (%)", "val_share": "Value Share (%)"})
        fig_brk = px.bar(
            brk_melt,
            x="bracket",
            y="share_pct",
            color="metric",
            barmode="group",
            color_discrete_sequence=[FINTECH_PALETTE["navy"], FINTECH_PALETTE["teal"]],
        )
        fig_brk.update_xaxes(title="Ticket Bracket")
        fig_brk.update_yaxes(title="Share (%)")
        style_plotly(fig_brk, height=350)
        st.plotly_chart(
            fig_brk,
            width="stretch",
            alt="Grouped bar chart contrasting transaction volume share versus value share across six ticket brackets",
        )

with col2:
    with st.container(border=True):
        st.subheader("Channel & device mix by settled value")
        ch_df = (
            df.groupby(["channel", "device_type"])
            .agg(
                txns=("transaction_id", "count"),
                tpv=("amount", "sum"),
                succ_rate=("status", lambda s: round(100.0 * (s == "SUCCESS").mean(), 2)),
            )
            .reset_index()
            .sort_values("tpv", ascending=False)
        )
        fig_ch = px.bar(
            ch_df,
            x="channel",
            y="tpv",
            color="device_type",
            hover_data={"txns": ":,", "succ_rate": ":.2f"},
        )
        fig_ch.update_xaxes(title="")
        fig_ch.update_yaxes(title="Transaction Value (USD)")
        style_plotly(fig_ch, height=350)
        st.plotly_chart(
            fig_ch,
            width="stretch",
            alt="Stacked bar chart showing transaction value across checkout channels broken down by device type",
        )

col3, col4 = st.columns(2)

with col3:
    with st.container(border=True):
        st.subheader("Gateway provider throughput & reliability")
        gw_df = (
            df.groupby("gateway_provider")
            .agg(
                txns=("transaction_id", "count"),
                tpv=("amount", "sum"),
                success_rate=("status", lambda s: round(100.0 * (s == "SUCCESS").mean(), 2)),
                failure_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
                reversal_rate=("status", lambda s: round(100.0 * (s == "REVERSED").mean(), 2)),
            )
            .reset_index()
            .sort_values("tpv", ascending=False)
        )
        st.dataframe(
            gw_df,
            hide_index=True,
            width="stretch",
            column_config={
                "gateway_provider": "Gateway",
                "txns": st.column_config.NumberColumn("Transactions", format="%d"),
                "tpv": st.column_config.NumberColumn("Total TPV", format="$%,.0f"),
                "success_rate": st.column_config.NumberColumn("Success %", format="%.2f%%"),
                "failure_rate": st.column_config.NumberColumn("Failure %", format="%.2f%%"),
                "reversal_rate": st.column_config.NumberColumn("Reversal %", format="%.2f%%"),
            },
            alt="Gateway provider volume, TPV, and success, failure, and reversal rates",
        )

with col4:
    with st.container(border=True):
        st.subheader("Processing fee revenue & MDR spread by payment rail")
        succ = df[df["status"] == "SUCCESS"]
        if len(succ) > 0:
            fee_df = (
                succ.groupby("method_name")
                .agg(
                    settled_tpv=("amount", "sum"),
                    proc_fees=("processing_fee_usd", "sum"),
                    gross_mdr=("amount", lambda s: float((s * succ.loc[s.index, "mdr_rate_pct"] / 100.0).sum())),
                )
                .reset_index()
            )
            fee_df["net_spread"] = (fee_df["gross_mdr"] - fee_df["proc_fees"]).round(2)
            fee_df = fee_df.sort_values("settled_tpv", ascending=False)
            st.dataframe(
                fee_df,
                hide_index=True,
                width="stretch",
                column_config={
                    "method_name": "Payment Method",
                    "settled_tpv": st.column_config.NumberColumn("Settled TPV", format="$%,.0f"),
                    "proc_fees": st.column_config.NumberColumn("Processing Cost", format="$%,.0f"),
                    "gross_mdr": st.column_config.NumberColumn("Gross MDR", format="$%,.0f"),
                    "net_spread": st.column_config.NumberColumn("Net Fee Spread", format="$%,.0f"),
                },
                alt="Payment method fee economics comparing gross MDR, processing costs, and net fee spread",
            )
        else:
            st.info("No SUCCESS transactions in current filter slice to compute settled fee spread.")

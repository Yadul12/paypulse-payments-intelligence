"""Page 3: Payment Success & Failure Analysis — Root Causes, Hourly Peaks & Retries."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from app_utils import (
    FINTECH_PALETTE,
    check_empty_slice,
    fmt_currency,
    get_core_data,
    get_filtered_transactions,
    render_download_bar,
    style_plotly,
)
from src.analytics_engine import compute_executive_kpis


df = get_filtered_transactions()
if check_empty_slice(df):
    st.stop()

kpis = compute_executive_kpis(df)
failed_df = df[df["status"] == "FAILED"]
retried = df[df["attempt_count"] > 1]
recovered = retried[retried["status"] == "SUCCESS"]
recovery_rate = (100.0 * len(recovered) / len(retried)) if len(retried) else 0.0

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption("Granular failure diagnostics across payment rails, failure codes, hourly maintenance/rush spikes, and gateway retries.")
    render_download_bar(df, prefix="success_failure")

with st.grid(4, gap="medium"):
    st.metric("Success rate", f"{kpis['success_rate_pct']:.2f}%", border=True, height="stretch")
    st.metric("Failure rate", f"{kpis['failure_rate_pct']:.2f}%", border=True, height="stretch")
    st.metric("Failed transaction value", fmt_currency(kpis["failed_transaction_value"]), border=True, height="stretch")
    st.metric("Multi-attempt retry recovery", f"{recovery_rate:.1f}%", border=True, height="stretch")

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.subheader("Failure reason Pareto (count & cumulative share)")
        if len(failed_df) > 0:
            fr = (
                failed_df.groupby("failure_reason")
                .agg(failed_txns=("transaction_id", "count"), failed_value=("amount", "sum"))
                .reset_index()
                .sort_values("failed_txns", ascending=False)
            )
            fr["cum_pct"] = (100.0 * fr["failed_txns"].cumsum() / fr["failed_txns"].sum()).round(1)
            fig_fr = make_subplots(specs=[[{"secondary_y": True}]])
            fig_fr.add_trace(
                go.Bar(
                    x=fr["failure_reason"],
                    y=fr["failed_txns"],
                    name="Failed Txns",
                    marker_color=FINTECH_PALETTE["coral"],
                ),
                secondary_y=False,
            )
            fig_fr.add_trace(
                go.Scatter(
                    x=fr["failure_reason"],
                    y=fr["cum_pct"],
                    name="Cumulative %",
                    mode="lines+markers",
                    line=dict(color=FINTECH_PALETTE["navy"], width=2.5),
                ),
                secondary_y=True,
            )
            fig_fr.update_yaxes(title_text="Failed Count", secondary_y=False)
            fig_fr.update_yaxes(title_text="Cumulative %", range=[0, 105], secondary_y=True)
            fig_fr.update_xaxes(tickangle=-25)
            style_plotly(fig_fr, height=370)
            st.plotly_chart(
                fig_fr,
                width="stretch",
                alt="Pareto chart ranking failure reasons by transaction count with cumulative percentage curve",
            )
        else:
            st.info("No FAILED transactions in current filter slice.")

with col2:
    with st.container(border=True):
        st.subheader("Hourly failure rate profile (maintenance & evening peaks)")
        hr = (
            df.groupby("hour")
            .agg(
                txns=("transaction_id", "count"),
                fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
                failed_val=("amount", lambda s: float(s[df.loc[s.index, "status"] == "FAILED"].sum())),
            )
            .reset_index()
        )
        fig_hr = make_subplots(specs=[[{"secondary_y": True}]])
        fig_hr.add_trace(
            go.Bar(x=hr["hour"], y=hr["txns"], name="Hourly Volume", marker_color="#94A3B8", opacity=0.45),
            secondary_y=False,
        )
        fig_hr.add_trace(
            go.Scatter(
                x=hr["hour"],
                y=hr["fail_rate"],
                name="Failure Rate (%)",
                mode="lines+markers",
                line=dict(color=FINTECH_PALETTE["coral"], width=2.5),
            ),
            secondary_y=True,
        )
        fig_hr.add_vrect(x0=0.5, x1=3.5, fillcolor="#F59E0B", opacity=0.14, line_width=0, annotation_text="01-03h Maint")
        fig_hr.add_vrect(x0=18.5, x1=22.5, fillcolor="#DC2626", opacity=0.12, line_width=0, annotation_text="19-22h Rush")
        fig_hr.update_xaxes(title="Hour of Day (0-23)", dtick=2)
        fig_hr.update_yaxes(title_text="Transaction Volume", secondary_y=False)
        fig_hr.update_yaxes(title_text="Failure Rate (%)", secondary_y=True)
        style_plotly(fig_hr, height=370)
        st.plotly_chart(
            fig_hr,
            width="stretch",
            alt="Dual-axis hourly chart showing failure spikes during 01-03h bank maintenance and 19-22h evening rush",
        )

# Payment Method x Hour Failure Heatmap
with st.container(border=True):
    st.subheader("Payment method × hour-of-day failure rate heatmap (%)")
    hm = (
        df.assign(is_fail=(df["status"] == "FAILED").astype(float) * 100.0)
        .pivot_table(index="method_name", columns="hour", values="is_fail", aggfunc="mean")
        .round(1)
    )
    fig_hm = px.imshow(
        hm,
        aspect="auto",
        color_continuous_scale="RdYlGn_r",
        labels=dict(x="Hour of Day (0-23)", y="Payment Method", color="Fail %"),
    )
    style_plotly(fig_hm, height=340)
    st.plotly_chart(
        fig_hm,
        width="stretch",
        alt="Heatmap of failure rates across payment methods and hours highlighting overnight Net Banking and Debit Card spikes",
    )

# Gateway SDK Version Impact
with st.container(border=True):
    st.subheader("Failure rate & latency by merchant gateway SDK version")
    att = get_core_data()["payment_attempts"]
    sub_att = att[att["transaction_id"].isin(df["transaction_id"])]
    avg_lat_by_tx = sub_att.groupby("transaction_id")["gateway_latency_ms"].mean()
    gw_ver = (
        df.assign(avg_lat=df["transaction_id"].map(avg_lat_by_tx))
        .groupby("gateway_version")
        .agg(
            merchants=("merchant_id", "nunique"),
            txns=("transaction_id", "count"),
            success_rate=("status", lambda s: round(100.0 * (s == "SUCCESS").mean(), 2)),
            failure_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
            failed_value=("amount", lambda s: round(float(s[df.loc[s.index, "status"] == "FAILED"].sum()), 2)),
            avg_latency_ms=("avg_lat", "mean"),
        )
        .reset_index()
        .sort_values("failure_rate", ascending=False)
    )
    st.dataframe(
        gw_ver,
        hide_index=True,
        width="stretch",
        column_config={
            "gateway_version": "SDK Version",
            "merchants": "Merchants",
            "txns": st.column_config.NumberColumn("Transactions", format="%d"),
            "success_rate": st.column_config.NumberColumn("Success %", format="%.2f%%"),
            "failure_rate": st.column_config.NumberColumn("Failure %", format="%.2f%%"),
            "failed_value": st.column_config.NumberColumn("Failed TPV", format="$%,.0f"),
            "avg_latency_ms": st.column_config.NumberColumn("Avg Latency (ms)", format="%.0f"),
        },
        alt="Comparison of merchant gateway SDK versions showing significantly higher failure rates on v1.9 Legacy",
    )

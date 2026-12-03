"""Page 8: Time-Series Analysis — Rolling Averages, Seasonality & Outage Forensics."""

from __future__ import annotations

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
    st.caption("Analyze daily/weekly/monthly dynamics, 7d & 30d rolling trends, day-of-week × hour patterns, and incident windows.")
    render_download_bar(df, prefix="time_series")

gran = st.segmented_control(
    "Time-series granularity",
    options=["Daily", "Weekly", "Monthly"],
    default="Daily",
    required=True,
)

if gran == "Daily":
    ts_df = (
        df.groupby("transaction_date")
        .agg(
            txns=("transaction_id", "count"),
            tpv=("amount", "sum"),
            fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
        )
        .reset_index()
        .rename(columns={"transaction_date": "period"})
        .sort_values("period")
    )
    ts_df["rolling_short"] = ts_df["tpv"].rolling(7, min_periods=1).mean()
    ts_df["rolling_long"] = ts_df["tpv"].rolling(30, min_periods=1).mean()
    short_lbl, long_lbl = "7-Day Rolling Avg", "30-Day Rolling Avg"
elif gran == "Weekly":
    ts_df = (
        df.assign(period=df["transaction_timestamp"].dt.to_period("W").apply(lambda p: p.start_time))
        .groupby("period")
        .agg(
            txns=("transaction_id", "count"),
            tpv=("amount", "sum"),
            fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
        )
        .reset_index()
        .sort_values("period")
    )
    ts_df["rolling_short"] = ts_df["tpv"].rolling(4, min_periods=1).mean()
    ts_df["rolling_long"] = ts_df["tpv"].rolling(12, min_periods=1).mean()
    short_lbl, long_lbl = "4-Week Rolling Avg", "12-Week Rolling Avg"
else:
    ts_df = (
        df.groupby("year_month")
        .agg(
            txns=("transaction_id", "count"),
            tpv=("amount", "sum"),
            fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)),
        )
        .reset_index()
        .rename(columns={"year_month": "period"})
        .sort_values("period")
    )
    ts_df["rolling_short"] = ts_df["tpv"].rolling(3, min_periods=1).mean()
    ts_df["rolling_long"] = ts_df["tpv"].expanding().mean()
    short_lbl, long_lbl = "3-Month Rolling Avg", "Cumulative Mean"

with st.container(border=True):
    st.subheader(f"{gran} transaction value (USD) with rolling trend lines")
    fig_ts = go.Figure()
    fig_ts.add_trace(
        go.Scatter(
            x=ts_df["period"],
            y=ts_df["tpv"],
            mode="lines",
            name=f"{gran} TPV",
            line=dict(color="rgba(100,116,139,0.55)", width=1.4),
        )
    )
    fig_ts.add_trace(
        go.Scatter(
            x=ts_df["period"],
            y=ts_df["rolling_short"],
            mode="lines",
            name=short_lbl,
            line=dict(color=FINTECH_PALETTE["navy"], width=2.4),
        )
    )
    fig_ts.add_trace(
        go.Scatter(
            x=ts_df["period"],
            y=ts_df["rolling_long"],
            mode="lines",
            name=long_lbl,
            line=dict(color=FINTECH_PALETTE["teal"], width=2.4, dash="dot"),
        )
    )
    fig_ts.update_yaxes(title="Transaction Value (USD)")
    style_plotly(fig_ts, height=370)
    st.plotly_chart(
        fig_ts,
        width="stretch",
        alt=f"{gran} transaction value time series with short and long rolling averages showing Q4 seasonal peak",
    )

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.subheader("Day-of-week × hour transaction volume heatmap")
        dow_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        piv_vol = (
            df.pivot_table(index="day_of_week", columns="hour", values="transaction_id", aggfunc="count", fill_value=0)
            .reindex([d for d in dow_order if d in df["day_of_week"].unique()])
        )
        fig_vol = px.imshow(
            piv_vol,
            aspect="auto",
            color_continuous_scale="Blues",
            labels=dict(x="Hour (0-23)", y="Day of Week", color="Txns"),
        )
        style_plotly(fig_vol, height=340)
        st.plotly_chart(
            fig_vol,
            width="stretch",
            alt="Heatmap of transaction volume by day of week and hour showing midday and Friday-Saturday evening peaks",
        )

with col2:
    with st.container(border=True):
        st.subheader("Sept 14–15, 2026 gateway outage forensic spotlight")
        win = df[
            (df["transaction_timestamp"] >= "2026-09-12")
            & (df["transaction_timestamp"] <= "2026-09-18 23:59:59")
        ]
        if len(win) > 0:
            gw_win = (
                win.groupby(["transaction_date", "gateway_provider"])
                .agg(fail_rate=("status", lambda s: round(100.0 * (s == "FAILED").mean(), 2)))
                .reset_index()
            )
            fig_out = px.line(
                gw_win,
                x="transaction_date",
                y="fail_rate",
                color="gateway_provider",
                markers=True,
                color_discrete_map={
                    "ApexGate": FINTECH_PALETTE["coral"],
                    "PayPulse Core": FINTECH_PALETTE["navy"],
                    "VaultPay": FINTECH_PALETTE["teal"],
                    "SwiftClear": FINTECH_PALETTE["amber"],
                },
            )
            fig_out.update_xaxes(title="Date")
            fig_out.update_yaxes(title="Failure Rate (%)")
            style_plotly(fig_out, height=340)
            st.plotly_chart(
                fig_out,
                width="stretch",
                alt="Multi-line gateway failure rate chart isolating the Sept 14-15 ApexGate incident spike",
            )
        else:
            st.info("Widen date filter to include Sept 12–18, 2026 to inspect the ApexGate outage window.")

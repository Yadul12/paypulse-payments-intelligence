"""Page 7: Anomaly Monitoring — Interpretable Statistical Triage (Non-Fraud Claims)."""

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
    get_full_anomaly_results,
    style_plotly,
)
from src.analytics_engine import export_dataframe_to_csv_bytes


df = get_filtered_transactions()
if check_empty_slice(df):
    st.stop()

st.info(
    "All flags on this page come from **interpretable statistical rules** (Category IQR + Z-score, Personal Z-score, "
    "3-hour velocity bursts, 1-hour repeated failure streaks, and 14-day rolling baseline spikes) on **synthetic data**. "
    "Flagged items indicate **unusual activity for analyst triage** — they are **NOT confirmed fraud cases**.",
    title="Statistical anomaly notice — Not confirmed fraud",
    icon=":material/policy:",
)

full_anom = get_full_anomaly_results()
active_ids = set(df["transaction_id"].values)
flagged = full_anom["flagged_transactions"]
flagged = flagged[flagged["transaction_id"].isin(active_ids)].copy()
vel_cust = full_anom["velocity_customers"]
rep_fail_cust = full_anom["repeated_fail_customers"]
daily_all = full_anom["daily_timeseries"]
daily_spikes = full_anom["daily_spikes"]

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(f"Showing statistical anomalies intersecting your active filter slice ({len(flagged):,} flagged transactions).")
    st.download_button(
        "Download anomaly triage queue (CSV)",
        data=export_dataframe_to_csv_bytes(
            flagged[
                [
                    "transaction_id", "transaction_timestamp", "customer_id", "merchant_name",
                    "merchant_category", "method_name", "amount", "status",
                    "cat_z_score", "personal_z_score", "txns_in_3h_window",
                    "failed_in_1h_window", "anomaly_reasons",
                ]
            ]
        ),
        file_name="paypulse_anomaly_triage_queue.csv",
        mime="text/csv",
        icon=":material/download:",
    )

ext_cnt = int(flagged["flag_extreme_value"].sum()) if len(flagged) else 0
vel_tx_cnt = int(flagged["flag_velocity_burst"].sum()) if len(flagged) else 0
rf_tx_cnt = int(flagged["flag_repeated_failures"].sum()) if len(flagged) else 0

with st.grid(4, gap="medium"):
    st.metric("Total flagged txns (slice)", f"{len(flagged):,}", border=True, height="stretch")
    st.metric("Extreme value outliers (IQR+Z)", f"{ext_cnt:,}", border=True, height="stretch")
    st.metric("High-velocity burst accounts", f"{len(vel_cust):,}", delta=f"{vel_tx_cnt:,} burst txns", delta_color="off", border=True, height="stretch")
    st.metric("Repeated-failure streak accounts", f"{len(rep_fail_cust):,}", delta=f"{rf_tx_cnt:,} streak txns", delta_color="off", border=True, height="stretch")

# Chart 1: Rolling 14-day Daily Failure Rate Anomaly Monitor
with st.container(border=True):
    st.subheader("Daily failure rate vs 14-day rolling baseline (Z > 2.5 incident detection)")
    fig_sp = go.Figure()
    fig_sp.add_trace(
        go.Scatter(
            x=daily_all["txn_date"],
            y=daily_all["fail_rate_pct"],
            mode="lines",
            name="Daily Failure Rate (%)",
            line=dict(color="#64748B", width=1.4),
        )
    )
    fig_sp.add_trace(
        go.Scatter(
            x=daily_all["txn_date"],
            y=daily_all["prior_14d_avg"],
            mode="lines",
            name="Prior 14-Day Rolling Baseline",
            line=dict(color=FINTECH_PALETTE["navy"], width=2.4),
        )
    )
    fig_sp.add_trace(
        go.Scatter(
            x=daily_spikes["txn_date"],
            y=daily_spikes["fail_rate_pct"],
            mode="markers",
            name="Rolling Spike (Z > 2.5)",
            marker=dict(color=FINTECH_PALETTE["coral"], size=11, symbol="diamond"),
            hovertemplate="Date: %{x|%Y-%m-%d}<br>Fail Rate: %{y:.2f}%<extra></extra>",
        )
    )
    fig_sp.update_yaxes(title="Daily Failure Rate (%)")
    style_plotly(fig_sp, height=340)
    st.plotly_chart(
        fig_sp,
        width="stretch",
        alt="Daily payment failure rate plotted against 14-day rolling baseline flagging the Sept 14-15 gateway outage spike",
    )

# Interactive Detector Switcher
detector_view = st.segmented_control(
    "Select statistical anomaly queue",
    options=[
        "All flagged transactions",
        "Extreme value (IQR + Z-Score)",
        "High-velocity bursts (3h)",
        "Repeated failed attempts (1h)",
    ],
    default="All flagged transactions",
    required=True,
)

with st.container(border=True):
    if detector_view == "High-velocity bursts (3h)":
        st.subheader("Customers with unusual 3-hour transaction bursts (>= 8 txns / 3h)")
        st.dataframe(
            vel_cust.head(50),
            hide_index=True,
            width="stretch",
            column_config={
                "customer_id": "Customer ID",
                "peak_txns_in_3h": "Peak Txns in 3h",
                "flagged_txn_count": "Flagged Txns",
                "total_flagged_value_usd": st.column_config.NumberColumn("Flagged Value", format="$%,.2f"),
                "customer_segment": "Segment",
            },
            alt="Triage list of customers exhibiting high-velocity transaction bursts within 3-hour rolling windows",
        )
    elif detector_view == "Repeated failed attempts (1h)":
        st.subheader("Customers with rapid repeated failure streaks (>= 4 FAILED / 1h)")
        st.dataframe(
            rep_fail_cust.head(50),
            hide_index=True,
            width="stretch",
            column_config={
                "customer_id": "Customer ID",
                "peak_fails_in_1h": "Peak Fails in 1h",
                "flagged_failed_txns": "Flagged Failed Txns",
                "failed_value_usd": st.column_config.NumberColumn("Failed Value", format="$%,.2f"),
                "primary_reason": "Primary Failure Reason",
            },
            alt="Triage list of customers with repeated rapid payment failures within 1-hour windows",
        )
    else:
        sub = flagged[flagged["flag_extreme_value"]] if detector_view == "Extreme value (IQR + Z-Score)" else flagged
        st.subheader(f"{detector_view} — Analyst triage table ({len(sub):,} records)")
        if len(sub) > 0:
            cols = [
                "transaction_id", "transaction_timestamp", "customer_id", "merchant_name",
                "merchant_category", "amount", "status", "cat_z_score",
                "txns_in_3h_window", "failed_in_1h_window", "anomaly_reasons",
            ]
            st.dataframe(
                sub.sort_values(["anomaly_flag_count", "cat_z_score"], ascending=False)[cols].head(100),
                hide_index=True,
                width="stretch",
                column_config={
                    "transaction_id": "Transaction ID",
                    "transaction_timestamp": "Timestamp",
                    "customer_id": "Customer",
                    "merchant_name": "Merchant",
                    "merchant_category": "Category",
                    "amount": st.column_config.NumberColumn("Amount", format="$%,.2f"),
                    "status": "Status",
                    "cat_z_score": st.column_config.NumberColumn("Cat Z", format="%.2f"),
                    "txns_in_3h_window": "3h Burst",
                    "failed_in_1h_window": "1h Fails",
                    "anomaly_reasons": "Triggered Statistical Rules",
                },
                alt="Transaction-level statistical anomaly triage queue showing triggered IQR, Z-score, velocity, and retry rules",
            )
        else:
            st.info("No flagged transactions match this detector in the current filter slice.")

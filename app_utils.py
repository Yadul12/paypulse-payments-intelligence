"""Shared cached data loaders, Plotly theme helpers, and export builders for PayPulse Streamlit app."""

from __future__ import annotations

import json
from typing import Dict

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics_engine import (
    build_enriched_transactions,
    compute_executive_kpis,
    detect_statistical_anomalies,
    export_dataframe_to_csv_bytes,
    filter_transactions,
    load_processed_tables,
)
from src.config import PROCESSED_DATA_DIR


FINTECH_PALETTE = {
    "navy": "#1D4ED8",
    "teal": "#0F9D8A",
    "emerald": "#16A34A",
    "amber": "#D97706",
    "coral": "#DC2626",
    "violet": "#7C3AED",
    "slate": "#64748B",
    "sky": "#0284C7",
}

STATUS_COLORS = {
    "SUCCESS": "#16A34A",
    "FAILED": "#DC2626",
    "REVERSED": "#D97706",
    "PENDING": "#64748B",
}


@st.cache_data(ttl="1h", show_spinner="Loading PayPulse synthetic warehouse (150k transactions)...")
def get_core_data() -> Dict[str, pd.DataFrame]:
    """Load all cleaned tables and pre-join the enriched analytical frame."""
    tables = load_processed_tables()
    enriched = build_enriched_transactions(tables)
    return {
        "enriched": enriched,
        "customers": tables["customers"],
        "merchants": tables["merchants"],
        "payment_methods": tables["payment_methods"],
        "payment_attempts": tables["payment_attempts"],
        "refunds": tables["refunds"],
        "status_history": tables["transaction_status_history"],
    }


@st.cache_data(ttl="1h", show_spinner="Computing interpretable statistical anomaly detectors...")
def get_full_anomaly_results() -> Dict[str, pd.DataFrame]:
    data = get_core_data()
    return detect_statistical_anomalies(data["enriched"])


@st.cache_data(ttl="1h")
def get_dq_audit() -> dict:
    path = PROCESSED_DATA_DIR / "data_quality_audit.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def get_filtered_transactions() -> pd.DataFrame:
    """Apply the current global sidebar filters stored in st.session_state."""
    df = get_core_data()["enriched"]
    date_rng = st.session_state.get("flt_date_range")
    if isinstance(date_rng, (tuple, list)) and len(date_rng) == 2:
        dr = (pd.Timestamp(date_rng[0]), pd.Timestamp(date_rng[1]))
    else:
        dr = None

    return filter_transactions(
        df,
        date_range=dr,
        merchant_categories=st.session_state.get("flt_categories") or None,
        merchant_tiers=st.session_state.get("flt_merchant_tiers") or None,
        merchant_ids=st.session_state.get("flt_merchants") or None,
        payment_methods=st.session_state.get("flt_payment_methods") or None,
        statuses=st.session_state.get("flt_statuses") or None,
        amount_range=st.session_state.get("flt_amount_range"),
        channels=st.session_state.get("flt_channels") or None,
        customer_segments=st.session_state.get("flt_segments") or None,
    )


def style_plotly(fig: go.Figure, height: int = 380, margin_t: int = 36) -> go.Figure:
    """Apply clean, theme-compatible financial styling to Plotly figures."""
    fig.update_layout(
        height=height,
        margin=dict(l=16, r=16, t=margin_t, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="rgba(148, 163, 184, 0.18)")
    return fig


def fmt_currency(val: float) -> str:
    if abs(val) >= 1_000_000:
        return f"${val / 1_000_000:,.2f}M"
    if abs(val) >= 1_000:
        return f"${val / 1_000:,.1f}K"
    return f"${val:,.2f}"


def render_download_bar(filtered_df: pd.DataFrame, prefix: str = "paypulse") -> None:
    """Render standardized downloadable CSV report buttons for the active slice."""
    kpis = compute_executive_kpis(filtered_df)
    kpi_df = pd.DataFrame([kpis])
    merch_df = (
        filtered_df.groupby(["merchant_id", "merchant_name", "merchant_category", "merchant_tier", "gateway_version"])
        .agg(
            total_txns=("transaction_id", "count"),
            total_value_usd=("amount", "sum"),
            settled_value_usd=("amount", lambda s: float(s[filtered_df.loc[s.index, "status"] == "SUCCESS"].sum())),
            failed_txns=("status", lambda s: int((s == "FAILED").sum())),
        )
        .reset_index()
    )
    merch_df["failure_rate_pct"] = (100.0 * merch_df["failed_txns"] / merch_df["total_txns"]).round(2)

    with st.popover("Export reports", icon=":material/download:"):
        st.caption(f"Exports reflect the active filter slice ({len(filtered_df):,} transactions).")
        st.download_button(
            "Download KPI summary (CSV)",
            data=export_dataframe_to_csv_bytes(kpi_df),
            file_name=f"{prefix}_kpi_summary.csv",
            mime="text/csv",
            width="stretch",
            key=f"dl_kpi_{prefix}",
        )
        st.download_button(
            "Download merchant scorecard (CSV)",
            data=export_dataframe_to_csv_bytes(merch_df),
            file_name=f"{prefix}_merchant_scorecard.csv",
            mime="text/csv",
            width="stretch",
            key=f"dl_merch_{prefix}",
        )
        sample_cap = min(len(filtered_df), 25_000)
        export_cols = [
            "transaction_id", "transaction_reference_id", "transaction_timestamp",
            "customer_id", "customer_segment", "merchant_id", "merchant_name",
            "merchant_category", "method_name", "channel", "gateway_provider",
            "amount", "status", "failure_reason", "processing_fee_usd", "refund_amount",
        ]
        st.download_button(
            f"Download transactions sample ({sample_cap:,} rows CSV)",
            data=export_dataframe_to_csv_bytes(filtered_df[export_cols].head(sample_cap)),
            file_name=f"{prefix}_filtered_transactions.csv",
            mime="text/csv",
            width="stretch",
            key=f"dl_txns_{prefix}",
        )


def check_empty_slice(df: pd.DataFrame) -> bool:
    if len(df) == 0:
        st.warning(
            "No transactions match your current sidebar filters. Reset or broaden filters in the sidebar to view analytics.",
            title="Empty filter slice",
            icon=":material/filter_alt_off:",
        )
        return True
    return False

"""Page 6: Refund & Reversal Analysis — Financial Leakage Waterfall, Reasons & SLA."""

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
from src.analytics_engine import compute_executive_kpis


df = get_filtered_transactions()
if check_empty_slice(df):
    st.stop()

kpis = compute_executive_kpis(df)
proc_rf = df[df["refund_status"] == "PROCESSED"].copy()
if len(proc_rf) > 0:
    proc_rf["turnaround_hours"] = (
        pd.to_datetime(proc_rf["completed_at"]) - pd.to_datetime(proc_rf["initiated_at"])
    ).dt.total_seconds() / 3600.0
    med_sla = float(proc_rf["turnaround_hours"].median())
else:
    med_sla = 0.0

with st.container(horizontal=True, vertical_alignment="center"):
    st.caption("Quantify post-authorization leakage across refunds, reversals, category return dynamics, and turnaround SLAs.")
    render_download_bar(df, prefix="refunds_reversals")

with st.grid(4, gap="medium"):
    st.metric("Processed refund value", fmt_currency(kpis["total_refund_value"]), border=True, height="stretch")
    st.metric("Refund rate (vs success)", f"{kpis['refund_rate_pct']:.2f}%", border=True, height="stretch")
    st.metric("Reversed transaction value", fmt_currency(kpis["reversed_transaction_value"]), border=True, height="stretch")
    st.metric("Median refund turnaround", f"{med_sla:.1f} hrs", border=True, height="stretch")

# Financial Leakage Waterfall
with st.container(border=True):
    st.subheader("End-to-end payment value retention waterfall (USD)")
    attempted = kpis["total_transaction_value"]
    failed_v = -kpis["failed_transaction_value"]
    rev_v = -kpis["reversed_transaction_value"]
    pend_v = -float(df.loc[df["status"] == "PENDING", "amount"].sum())
    ref_v = -kpis["total_refund_value"]
    net_retained = attempted + failed_v + rev_v + pend_v + ref_v

    fig_wf = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=["absolute", "relative", "relative", "relative", "relative", "total"],
            x=["Attempted TPV", "Failed Txns", "Reversed Txns", "Pending Txns", "Processed Refunds", "Net Retained Value"],
            y=[attempted, failed_v, rev_v, pend_v, ref_v, net_retained],
            text=[
                fmt_currency(attempted),
                fmt_currency(failed_v),
                fmt_currency(rev_v),
                fmt_currency(pend_v),
                fmt_currency(ref_v),
                fmt_currency(net_retained),
            ],
            textposition="outside",
            decreasing=dict(marker=dict(color=FINTECH_PALETTE["coral"])),
            increasing=dict(marker=dict(color=FINTECH_PALETTE["navy"])),
            totals=dict(marker=dict(color=FINTECH_PALETTE["emerald"])),
        )
    )
    fig_wf.update_yaxes(title="USD")
    style_plotly(fig_wf, height=370)
    st.plotly_chart(
        fig_wf,
        width="stretch",
        alt="Waterfall chart tracking attempted transaction value down through failed, reversed, pending, and refunded leakage to net retained value",
    )

col1, col2 = st.columns(2)

with col1:
    with st.container(border=True):
        st.subheader("Processed refunds by reason & type (Full vs Partial)")
        if len(proc_rf) > 0:
            rr = (
                proc_rf.groupby(["refund_reason", "refund_type"])
                .agg(refunds=("refund_id", "count"), refund_val=("refund_amount", "sum"))
                .reset_index()
                .sort_values("refund_val", ascending=False)
            )
            fig_rr = px.bar(
                rr,
                x="refund_reason",
                y="refund_val",
                color="refund_type",
                barmode="stack",
                color_discrete_map={"FULL": FINTECH_PALETTE["navy"], "PARTIAL": FINTECH_PALETTE["amber"]},
            )
            fig_rr.update_xaxes(title="", tickangle=-20)
            fig_rr.update_yaxes(title="Processed Refund Value (USD)")
            style_plotly(fig_rr, height=350)
            st.plotly_chart(
                fig_rr,
                width="stretch",
                alt="Stacked bar chart of processed refund dollars by refund reason split between full and partial refunds",
            )
        else:
            st.info("No processed refunds in current filter slice.")

with col2:
    with st.container(border=True):
        st.subheader("Refund rate (%) & value by merchant category")
        cat_rf = (
            df.groupby("merchant_category")
            .agg(
                succ_cnt=("status", lambda s: int((s == "SUCCESS").sum())),
                ref_cnt=("refund_status", lambda s: int((s == "PROCESSED").sum())),
                ref_val=("refund_amount", lambda s: float(s[df.loc[s.index, "refund_status"] == "PROCESSED"].sum())),
            )
            .reset_index()
        )
        cat_rf["refund_rate_pct"] = (100.0 * cat_rf["ref_cnt"] / cat_rf["succ_cnt"].replace(0, pd.NA)).fillna(0).round(2)
        cat_rf = cat_rf.sort_values("refund_rate_pct", ascending=True)
        fig_cr = px.bar(
            cat_rf,
            y="merchant_category",
            x="refund_rate_pct",
            orientation="h",
            text=cat_rf["refund_rate_pct"].map(lambda v: f"{v:.1f}%"),
            color_discrete_sequence=[FINTECH_PALETTE["coral"]],
            hover_data={"ref_cnt": ":,", "ref_val": ":$,.0f"},
        )
        fig_cr.update_traces(textposition="outside", cliponaxis=False)
        fig_cr.update_xaxes(title="Refund Rate (% of Successful Txns)", range=[0, max(float(cat_rf["refund_rate_pct"].max()) * 1.24, 1.0)])
        fig_cr.update_yaxes(title="")
        style_plotly(fig_cr, height=350)
        fig_cr.update_layout(margin=dict(l=16, r=42, t=30, b=16))
        st.plotly_chart(
            fig_cr,
            width="stretch",
            alt="Horizontal bar chart comparing refund rates across merchant categories with Fashion and Travel highest",
        )

# Reversals by Payment Method & Gateway
with st.container(border=True):
    st.subheader("Technical reversal exposure by payment method & gateway")
    rev_tbl = (
        df.groupby(["method_name", "gateway_provider"])
        .agg(
            total_txns=("transaction_id", "count"),
            reversed_txns=("status", lambda s: int((s == "REVERSED").sum())),
            reversed_value=("amount", lambda s: float(s[df.loc[s.index, "status"] == "REVERSED"].sum())),
        )
        .reset_index()
    )
    rev_tbl["reversal_rate_pct"] = (100.0 * rev_tbl["reversed_txns"] / rev_tbl["total_txns"]).round(2)
    rev_tbl = rev_tbl.sort_values("reversed_value", ascending=False)
    st.dataframe(
        rev_tbl,
        hide_index=True,
        width="stretch",
        column_config={
            "method_name": "Payment Method",
            "gateway_provider": "Gateway",
            "total_txns": st.column_config.NumberColumn("Total Txns", format="%d"),
            "reversed_txns": st.column_config.NumberColumn("Reversed Txns", format="%d"),
            "reversal_rate_pct": st.column_config.NumberColumn("Reversal %", format="%.2f%%"),
            "reversed_value": st.column_config.NumberColumn("Reversed Value", format="$%,.0f"),
        },
        alt="Breakdown of technical reversals by payment method and gateway provider",
    )

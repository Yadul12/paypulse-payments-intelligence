"""
PayPulse Static GitHub Pages Builder.

Exports pre-computed digital payments analytics, merchant intelligence,
interpretable statistical anomaly triage outputs, and executive insights into
`docs/data/` and copies the static HTML/CSS/JS workbench into `docs/`.

IMPORTANT: Preserves existing markdown docs, diagrams, and screenshots in `docs/`.
"""

from __future__ import annotations

import json
import math
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.analytics_engine import (  # noqa: E402
    build_enriched_transactions,
    compute_executive_kpis,
    detect_statistical_anomalies,
    load_processed_tables,
)
from src.config import (  # noqa: E402
    DATASET_DISCLAIMER,
    DATE_END,
    DATE_START,
    DIAGRAMS_DIR,
    DOCS_DIR,
    PROCESSED_DATA_DIR,
    SCREENSHOTS_DIR,
)
from src.insights_generator import generate_evidence_based_insights  # noqa: E402

STATIC_SRC_DIR = PROJECT_ROOT / "static_site"


def _sanitize(obj: Any) -> Any:
    if obj is None:
        return None
    if isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        if math.isnan(val) or math.isinf(val):
            return None
        return round(val, 4)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp, datetime)):
        return obj.isoformat()
    if pd.isna(obj):
        return None
    return obj


def _write_json(path: Path, payload: Any) -> None:
    clean = _sanitize(payload)
    path.write_text(json.dumps(clean, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")


def build_static_site() -> None:
    tables = load_processed_tables(include_history=False)
    df = build_enriched_transactions(tables)
    kpis = compute_executive_kpis(df)
    anomalies = detect_statistical_anomalies(df)
    insights = generate_evidence_based_insights(df, tables["payment_attempts"], anomalies)

    # Preserve existing docs/*.md, docs/diagrams/, docs/screenshots/
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    assets_dst = DOCS_DIR / "assets"
    data_dst = DOCS_DIR / "data"
    figures_dst = DOCS_DIR / "figures"
    for d in (assets_dst, data_dst, figures_dst):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    shutil.copy2(STATIC_SRC_DIR / "index.html", DOCS_DIR / "index.html")
    shutil.copytree(STATIC_SRC_DIR / "assets", assets_dst, dirs_exist_ok=True)
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")

    copied_figures = []
    for src_dir, kind in ((DIAGRAMS_DIR, "Architecture & Schema"), (SCREENSHOTS_DIR, "Reference Preview")):
        if src_dir.exists():
            for p in sorted(src_dir.glob("*.png")):
                shutil.copy2(p, figures_dst / p.name)
                copied_figures.append({"filename": p.name, "label": f"{kind}: {p.stem.replace('_', ' ').title()}"})

    # 1. Overview Cube (year_month, merchant_category, method_name, channel)
    work = df.copy()
    work["is_succ"] = (work["status"] == "SUCCESS").astype(int)
    work["is_fail"] = (work["status"] == "FAILED").astype(int)
    work["is_rev"] = (work["status"] == "REVERSED").astype(int)
    work["is_pend"] = (work["status"] == "PENDING").astype(int)
    work["succ_val"] = np.where(work["status"] == "SUCCESS", work["amount"], 0.0)
    work["fail_val"] = np.where(work["status"] == "FAILED", work["amount"], 0.0)
    work["rev_val"] = np.where(work["status"] == "REVERSED", work["amount"], 0.0)
    work["proc_ref"] = (work["refund_status"] == "PROCESSED").astype(int)
    work["proc_ref_val"] = np.where(work["refund_status"] == "PROCESSED", work["refund_amount"], 0.0)
    work["lost_mdr"] = np.where(
        work["status"].isin(["FAILED", "REVERSED"]),
        work["amount"] * work["mdr_rate_pct"] / 100.0,
        0.0,
    )

    cube = []
    for (m, c, pm, ch), g in work.groupby(["year_month", "merchant_category", "method_name", "channel"], sort=True):
        cube.append(
            {
                "m": str(m),
                "c": str(c),
                "pm": str(pm),
                "ch": str(ch),
                "n": int(len(g)),
                "sn": int(g["is_succ"].sum()),
                "fn": int(g["is_fail"].sum()),
                "rn": int(g["is_rev"].sum()),
                "pn": int(g["is_pend"].sum()),
                "tv": round(float(g["amount"].sum()), 2),
                "sv": round(float(g["succ_val"].sum()), 2),
                "fv": round(float(g["fail_val"].sum()), 2),
                "rv": round(float(g["rev_val"].sum()), 2),
                "fee": round(float(g["processing_fee_usd"].sum()), 2),
                "refn": int(g["proc_ref"].sum()),
                "refv": round(float(g["proc_ref_val"].sum()), 2),
                "lmdr": round(float(g["lost_mdr"].sum()), 2),
            }
        )
    _write_json(data_dst / "overview.json", {"baseline_kpis": kpis, "cube": cube})

    # 2. Trends (daily timeseries + hourly bimodal profile)
    daily = anomalies["daily_timeseries"].copy()
    daily["txn_date"] = pd.to_datetime(daily["txn_date"]).dt.strftime("%Y-%m-%d")
    hourly = (
        work.groupby("hour", as_index=False)
        .agg(
            txns=("transaction_id", "count"),
            tpv=("amount", "sum"),
            fail_rate_pct=("is_fail", lambda s: round(float(s.mean() * 100), 2)),
            fail_val=("fail_val", "sum"),
        )
        .sort_values("hour")
    )
    _write_json(
        data_dst / "trends.json",
        {"daily_timeseries": daily.to_dict(orient="records"), "hourly_profile": hourly.to_dict(orient="records")},
    )

    # 3. Segments (SDK versions, Ticket buckets, Customer segments, Merchant tiers)
    sdk_df = (
        work.groupby("gateway_version", as_index=False)
        .agg(
            merchants=("merchant_id", "nunique"),
            txns=("transaction_id", "count"),
            tpv=("amount", "sum"),
            success_rate_pct=("is_succ", lambda s: round(float(s.mean() * 100), 2)),
            failure_rate_pct=("is_fail", lambda s: round(float(s.mean() * 100), 2)),
        )
        .sort_values("failure_rate_pct", ascending=False)
    )

    tb_bins = [0, 49.999, 199.999, 499.999, 999.999, 1e9]
    tb_labels = ["<$50", "$50-$199", "$200-$499", "$500-$999", "$1,000+"]
    work["ticket_bucket"] = pd.cut(work["amount"], bins=tb_bins, labels=tb_labels).astype(str)
    tk_df = work.groupby("ticket_bucket", as_index=False).agg(
        txns=("transaction_id", "count"),
        tpv=("amount", "sum"),
        failure_rate_pct=("is_fail", lambda s: round(float(s.mean() * 100), 2)),
    )
    tk_df["ord"] = tk_df["ticket_bucket"].map({l: i for i, l in enumerate(tb_labels)})
    tk_df = tk_df.sort_values("ord").drop(columns=["ord"]).rename(columns={"ticket_bucket": "bucket"})

    cseg_df = (
        work.groupby("customer_segment", as_index=False)
        .agg(txns=("transaction_id", "count"), tpv=("amount", "sum"), avg_ticket=("amount", "mean"))
        .sort_values("tpv", ascending=False)
    )
    mtier_df = (
        work.groupby("merchant_tier", as_index=False)
        .agg(
            merchants=("merchant_id", "nunique"),
            txns=("transaction_id", "count"),
            tpv=("amount", "sum"),
            success_rate_pct=("is_succ", lambda s: round(float(s.mean() * 100), 2)),
        )
        .sort_values("tpv", ascending=False)
    )
    _write_json(
        data_dst / "segments.json",
        {
            "sdk_versions": sdk_df.to_dict(orient="records"),
            "ticket_buckets": tk_df.to_dict(orient="records"),
            "customer_segments": cseg_df.to_dict(orient="records"),
            "merchant_tiers": mtier_df.to_dict(orient="records"),
        },
    )

    # 4. Deep Dive: Failure reasons, Retries, Refunds, Merchant Pareto & Scorecard, Anomalies
    tech_reasons = {"Issuer Bank Timeout", "Gateway Network Error", "Bank Server Maintenance"}
    failed = work[work["status"] == "FAILED"]
    fr_df = (
        failed.groupby("failure_reason", as_index=False)
        .agg(txns=("transaction_id", "count"), lost_val=("amount", "sum"))
        .sort_values("txns", ascending=False)
    )
    fr_df["is_technical"] = fr_df["failure_reason"].isin(tech_reasons)
    fr_df["classification"] = np.where(fr_df["is_technical"], "Technical / Recoverable", "Card / Bank / Balance Decline")
    fr_df["share_pct"] = (fr_df["txns"] / len(failed) * 100).round(2)

    work["attempt_bucket"] = np.where(
        work["attempt_count"] == 1, "1 Attempt", np.where(work["attempt_count"] == 2, "2 Attempts", "3+ Attempts")
    )
    ret_df = (
        work.groupby("attempt_bucket", as_index=False)
        .agg(
            txns=("transaction_id", "count"),
            settled_tpv=("succ_val", "sum"),
            success_rate_pct=("is_succ", lambda s: round(float(s.mean() * 100), 2)),
        )
    )

    ref_cat = (
        work.groupby("merchant_category", as_index=False)
        .agg(settled_txns=("is_succ", "sum"), refund_count=("proc_ref", "sum"), refund_val=("proc_ref_val", "sum"))
    )
    ref_cat["refund_rate_pct"] = np.where(
        ref_cat["settled_txns"] > 0, (ref_cat["refund_count"] / ref_cat["settled_txns"] * 100).round(2), 0.0
    )
    ref_cat = ref_cat.sort_values("refund_rate_pct", ascending=False)

    proc_ref = tables["refunds"][tables["refunds"]["refund_status"] == "PROCESSED"].copy()
    proc_ref["turnaround_h"] = (proc_ref["completed_at"] - proc_ref["initiated_at"]).dt.total_seconds() / 3600.0
    sla_bins = [-1, 12, 24, 48, 1e6]
    sla_labels = ["<= 12h", "12-24h", "24-48h", "> 48h (SLA Tail)"]
    proc_ref["bucket"] = pd.cut(proc_ref["turnaround_h"], bins=sla_bins, labels=sla_labels).astype(str)
    sla_df = proc_ref.groupby("bucket", as_index=False).agg(count=("refund_id", "count"))
    sla_df["ord"] = sla_df["bucket"].map({l: i for i, l in enumerate(sla_labels)})
    sla_df = sla_df.sort_values("ord").drop(columns=["ord"])

    # Merchant scorecard (all 1,000 merchants, zero customer PII)
    m_df = (
        work.groupby(["merchant_id", "merchant_name", "merchant_category", "merchant_tier", "gateway_version"], as_index=False)
        .agg(
            txns=("transaction_id", "count"),
            tpv=("amount", "sum"),
            settled_tpv=("succ_val", "sum"),
            succ_cnt=("is_succ", "sum"),
            fail_cnt=("is_fail", "sum"),
            refund_cnt=("proc_ref", "sum"),
        )
        .sort_values("tpv", ascending=False)
    )
    m_df["success_rate_pct"] = (m_df["succ_cnt"] / m_df["txns"] * 100).round(2)
    m_df["failure_rate_pct"] = (m_df["fail_cnt"] / m_df["txns"] * 100).round(2)
    m_df["refund_rate_pct"] = np.where(m_df["succ_cnt"] > 0, (m_df["refund_cnt"] / m_df["succ_cnt"] * 100).round(2), 0.0)
    m_df = m_df.drop(columns=["succ_cnt", "fail_cnt", "refund_cnt"])

    total_m_tpv = float(m_df["tpv"].sum())
    m_sorted = m_df["tpv"].values
    pareto_pts = []
    for pct in (1, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100):
        k_n = max(1, int(round(len(m_sorted) * pct / 100.0)))
        pareto_pts.append({"pct_merchants": pct, "cum_tpv_share_pct": round(float(m_sorted[:k_n].sum() / total_m_tpv * 100), 2)})

    # Anomalies (anonymized customer_id, NO full_name/email)
    flg = anomalies["flagged_transactions"].copy()
    flg["timestamp"] = pd.to_datetime(flg["transaction_timestamp"]).dt.strftime("%Y-%m-%d %H:%M")
    rule_counts = [
        {"rule": "Extreme Value (Category IQR + Z>4)", "count": int(flg["flag_extreme_value"].sum())},
        {"rule": "Personal Spend Spike (Z>=4.5)", "count": int(flg["flag_personal_value_spike"].sum())},
        {"rule": "3h Velocity Burst (>=8 txns)", "count": int(flg["flag_velocity_burst"].sum())},
        {"rule": "1h Repeated Failures (>=4 FAILED)", "count": int(flg["flag_repeated_failures"].sum())},
        {"rule": "Daily 14d Rolling Failure Spikes (Z>2.5)", "count": int(len(anomalies["daily_spikes"]))},
    ]
    flg_top = (
        flg.sort_values(["anomaly_flag_count", "cat_z_score", "amount"], ascending=[False, False, False])
        .head(250)[
            [
                "transaction_id",
                "timestamp",
                "merchant_category",
                "method_name",
                "amount",
                "status",
                "anomaly_reasons",
                "cat_z_score",
                "txns_in_3h_window",
                "failed_in_1h_window",
            ]
        ]
    )

    _write_json(
        data_dst / "deep_dive.json",
        {
            "failure_reasons": fr_df.to_dict(orient="records"),
            "retry_funnel": ret_df.to_dict(orient="records"),
            "refund_by_category": ref_cat.to_dict(orient="records"),
            "refund_sla_buckets": sla_df.to_dict(orient="records"),
            "merchant_pareto": pareto_pts,
            "merchants_scorecard": m_df.to_dict(orient="records"),
            "anomalies": {
                "rule_counts": rule_counts,
                "velocity_customers": anomalies["velocity_customers"].head(100).to_dict(orient="records"),
                "repeated_fail_customers": anomalies["repeated_fail_customers"].head(100).to_dict(orient="records"),
                "flagged_queue": flg_top.to_dict(orient="records"),
            },
        },
    )

    # 5. Insights & Governance Reports
    exec_md = (DOCS_DIR / "EXECUTIVE_INSIGHTS_REPORT.md").read_text(encoding="utf-8")
    dict_md = (DOCS_DIR / "DATA_DICTIONARY.md").read_text(encoding="utf-8")
    dq_audit = json.loads((PROCESSED_DATA_DIR / "data_quality_audit.json").read_text(encoding="utf-8"))
    roadmap = [
        {
            "horizon": "Days 1–30 (Quick Wins)",
            "initiative": "Automated multi-gateway circuit breakers (ApexGate failover), shift recurring billing out of 01–03h maintenance window, velocity cooldowns",
            "targets": "INS-03, INS-04, INS-07, INS-13",
            "focus": "Immediate reduction in technical timeout spikes & rapid retry storms",
        },
        {
            "horizon": "Days 31–60 (Core Uplift)",
            "initiative": "Enterprise/Mid-Market v1.9 Legacy -> v3.2 Modern SDK migration sprint; decline-code-aware silent retries; Net Banking fallback prompts",
            "targets": "INS-01, INS-02, INS-06, INS-10",
            "focus": "Recoverable TPV lift across highest-failure rails & legacy integrations",
        },
        {
            "horizon": "Days 61–90 (Strategic Yield)",
            "initiative": "3DS2 frictionless TRA exemptions for $1,000+ & SMB/Premium tickets; vertical wallet-credit refunds; instant-rail <48h refund SLA",
            "targets": "INS-08, INS-09, INS-11, INS-12, INS-14",
            "focus": "Higher net retained TPV, lower non-refundable scheme fees, Q4 surge resilience",
        },
    ]
    _write_json(
        data_dst / "insights.json",
        {
            "insights": insights,
            "roadmap": roadmap,
            "data_quality_audit": dq_audit,
            "executive_report_md": exec_md,
            "data_dictionary_md": dict_md,
        },
    )

    # 6. Metadata
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    _write_json(
        data_dst / "metadata.json",
        {
            "project": "PayPulse",
            "date_start": DATE_START,
            "date_end": DATE_END,
            "built_at_utc": built_at,
            "disclaimer": DATASET_DISCLAIMER,
            "filters": {
                "months": sorted(work["year_month"].unique().tolist()),
                "categories": sorted(work["merchant_category"].unique().tolist()),
                "rails": sorted(work["method_name"].unique().tolist()),
                "channels": sorted(work["channel"].unique().tolist()),
            },
            "figures": copied_figures,
            "metric_definitions": {
                "total_transactions": {"name": "Cleaned Transactions", "formula": "COUNT(transactions)", "notes": "151,785 raw records cleaned to 150,000 valid transactions after duplicate & anomaly remediation."},
                "total_tpv": {"name": "Total Payment Volume (Attempted TPV)", "formula": "SUM(amount)", "notes": "Gross payment demand across all 7 payment rails and 5 checkout channels."},
                "settled_tpv": {"name": "Settled Payment Value", "formula": "SUM(amount WHERE status = 'SUCCESS')", "notes": "Completed payment volume generating merchant settlement and processing fees."},
                "success_rate": {"name": "Payment Success Rate", "formula": "COUNT(SUCCESS) / COUNT(All Transactions)", "notes": "Authorization + settlement conversion rate across attempted transactions."},
                "failure_rate": {"name": "Payment Failure Rate", "formula": "COUNT(FAILED) / COUNT(All Transactions)", "notes": "Includes card declines, insufficient funds, timeouts, network errors, and bank maintenance."},
                "reversal_rate": {"name": "Reversal Rate", "formula": "COUNT(REVERSED) / COUNT(All Transactions)", "notes": "Authorized transactions subsequently auto-reversed due to settlement lag or timeout."},
                "refund_rate": {"name": "Processed Refund Rate", "formula": "COUNT(Processed Refunds) / COUNT(SUCCESS)", "notes": "Share of successful transactions later refunded; refund value rate = Refund $ / Settled TPV."},
                "active_entities": {"name": "Active Customers & Merchants", "formula": "COUNT(DISTINCT customer_id) & COUNT(DISTINCT merchant_id)", "notes": "Portfolio-level active entities across the 12-month synthetic window."},
            },
        },
    )

    for p in (
        DOCS_DIR / "index.html",
        DOCS_DIR / ".nojekyll",
        assets_dst / "css" / "workbench.css",
        assets_dst / "js" / "workbench.js",
        data_dst / "metadata.json",
        data_dst / "overview.json",
        data_dst / "trends.json",
        data_dst / "segments.json",
        data_dst / "deep_dive.json",
        data_dst / "insights.json",
    ):
        assert p.exists() and (p.stat().st_size > 0 or p.name == ".nojekyll"), f"Missing output: {p}"
    total_kb = sum(f.stat().st_size for f in data_dst.glob("*.json")) / 1024.0
    print(f"Built PayPulse static workbench in {DOCS_DIR} (JSON payload: {total_kb:.1f} KB, figures: {len(copied_figures)})")


if __name__ == "__main__":
    build_static_site()

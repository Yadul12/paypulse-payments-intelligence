"""
PayPulse Core Analytics, Anomaly Detection & Filtering Engine.

Provides canonical Python implementations of all platform KPIs, statistical
anomaly detectors (strictly interpretable statistical methods — NOT confirmed
fraud claims), interactive dashboard filtering, and report export helpers.

All calculations are designed to reconcile 100% with PostgreSQL views
(`vw_executive_kpis`) and Power BI DAX measures.
"""

from __future__ import annotations

from typing import Dict, Iterable, Optional, Tuple

import numpy as np
import pandas as pd

from src.config import PROCESSED_DATA_DIR


def load_processed_tables(include_history: bool = True) -> Dict[str, pd.DataFrame]:
    """Load cleaned PayPulse tables from Parquet (fallback CSV)."""
    names = [
        "payment_methods",
        "customers",
        "merchants",
        "transactions",
        "payment_attempts",
        "refunds",
    ]
    if include_history:
        names.append("transaction_status_history")
    tables: Dict[str, pd.DataFrame] = {}
    for name in names:
        pq = PROCESSED_DATA_DIR / f"{name}.parquet"
        csv = PROCESSED_DATA_DIR / f"{name}.csv"
        if pq.exists():
            df = pd.read_parquet(pq)
        else:
            df = pd.read_csv(csv, low_memory=False)
        tables[name] = df

    # Ensure datetime types on timestamp columns
    tables["transactions"]["transaction_timestamp"] = pd.to_datetime(
        tables["transactions"]["transaction_timestamp"]
    )
    tables["payment_attempts"]["attempt_timestamp"] = pd.to_datetime(
        tables["payment_attempts"]["attempt_timestamp"]
    )
    tables["refunds"]["initiated_at"] = pd.to_datetime(tables["refunds"]["initiated_at"])
    tables["refunds"]["completed_at"] = pd.to_datetime(tables["refunds"]["completed_at"])
    tables["customers"]["signup_date"] = pd.to_datetime(tables["customers"]["signup_date"])
    tables["merchants"]["onboarding_date"] = pd.to_datetime(tables["merchants"]["onboarding_date"])
    return tables


def build_enriched_transactions(tables: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Create the wide analytical transactions frame matching vw_enriched_transactions."""
    tx = tables["transactions"].copy()
    tx = tx.merge(
        tables["customers"][
            ["customer_id", "full_name", "region", "customer_segment", "kyc_tier", "risk_tier", "signup_date"]
        ].rename(columns={"full_name": "customer_name", "region": "customer_region"}),
        on="customer_id",
        how="left",
    )
    tx = tx.merge(
        tables["merchants"][
            [
                "merchant_id",
                "merchant_name",
                "merchant_category",
                "merchant_tier",
                "region",
                "mdr_rate_pct",
                "settlement_cycle_days",
                "gateway_version",
            ]
        ].rename(columns={"region": "merchant_region"}),
        on="merchant_id",
        how="left",
    )
    tx = tx.merge(
        tables["payment_methods"][
            ["payment_method_id", "method_code", "method_name", "rail_category"]
        ],
        on="payment_method_id",
        how="left",
    )
    rf = tables["refunds"][
        ["transaction_id", "refund_id", "refund_amount", "refund_type", "refund_reason", "refund_status", "initiated_at", "completed_at"]
    ]
    tx = tx.merge(rf, on="transaction_id", how="left")
    tx["refund_amount"] = tx["refund_amount"].fillna(0.0)

    ts = pd.to_datetime(tx["transaction_timestamp"])
    tx["transaction_date"] = ts.dt.floor("D")
    tx["year_month"] = ts.dt.strftime("%Y-%m")
    tx["hour"] = ts.dt.hour
    tx["day_of_week"] = ts.dt.day_name()
    tx["day_of_week_num"] = ts.dt.day_of_week
    return tx


def filter_transactions(
    df: pd.DataFrame,
    date_range: Optional[Tuple[pd.Timestamp, pd.Timestamp]] = None,
    merchant_categories: Optional[Iterable[str]] = None,
    merchant_tiers: Optional[Iterable[str]] = None,
    merchant_ids: Optional[Iterable[str]] = None,
    payment_methods: Optional[Iterable[str]] = None,
    statuses: Optional[Iterable[str]] = None,
    amount_range: Optional[Tuple[float, float]] = None,
    channels: Optional[Iterable[str]] = None,
    customer_segments: Optional[Iterable[str]] = None,
) -> pd.DataFrame:
    """Apply composable analytical filters to the enriched transactions frame."""
    mask = pd.Series(True, index=df.index)

    if date_range is not None:
        start_d, end_d = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
        # Include full end day
        end_inclusive = end_d + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        mask &= (df["transaction_timestamp"] >= start_d) & (df["transaction_timestamp"] <= end_inclusive)

    if merchant_categories:
        mask &= df["merchant_category"].isin(list(merchant_categories))

    if merchant_tiers:
        mask &= df["merchant_tier"].isin(list(merchant_tiers))

    if merchant_ids:
        mask &= df["merchant_id"].isin(list(merchant_ids))

    if payment_methods:
        mask &= df["method_name"].isin(list(payment_methods))

    if statuses:
        mask &= df["status"].isin(list(statuses))

    if amount_range is not None:
        lo, hi = float(amount_range[0]), float(amount_range[1])
        mask &= (df["amount"] >= lo) & (df["amount"] <= hi)

    if channels:
        mask &= df["channel"].isin(list(channels))

    if customer_segments:
        mask &= df["customer_segment"].isin(list(customer_segments))

    return df.loc[mask].copy()


def compute_executive_kpis(df: pd.DataFrame) -> Dict[str, float | int]:
    """Compute canonical executive KPIs matching PostgreSQL vw_executive_kpis."""
    total_txns = int(len(df))
    if total_txns == 0:
        return {
            "total_transactions": 0,
            "successful_transactions": 0,
            "failed_transactions": 0,
            "reversed_transactions": 0,
            "pending_transactions": 0,
            "success_rate_pct": 0.0,
            "failure_rate_pct": 0.0,
            "reversal_rate_pct": 0.0,
            "total_transaction_value": 0.0,
            "successful_transaction_value": 0.0,
            "failed_transaction_value": 0.0,
            "reversed_transaction_value": 0.0,
            "average_transaction_value": 0.0,
            "median_transaction_value": 0.0,
            "total_processing_fees": 0.0,
            "processed_refund_count": 0,
            "total_refund_value": 0.0,
            "refund_rate_pct": 0.0,
            "refund_value_rate_pct": 0.0,
            "unique_customers": 0,
            "active_merchants": 0,
            "estimated_lost_mdr_usd": 0.0,
        }

    succ_mask = df["status"] == "SUCCESS"
    fail_mask = df["status"] == "FAILED"
    rev_mask = df["status"] == "REVERSED"
    pend_mask = df["status"] == "PENDING"
    proc_ref_mask = df["refund_status"] == "PROCESSED"

    succ_cnt = int(succ_mask.sum())
    fail_cnt = int(fail_mask.sum())
    rev_cnt = int(rev_mask.sum())
    pend_cnt = int(pend_mask.sum())

    total_val = float(df["amount"].sum())
    succ_val = float(df.loc[succ_mask, "amount"].sum())
    fail_val = float(df.loc[fail_mask, "amount"].sum())
    rev_val = float(df.loc[rev_mask, "amount"].sum())

    proc_ref_cnt = int(proc_ref_mask.sum())
    proc_ref_val = float(df.loc[proc_ref_mask, "refund_amount"].sum())

    lost_mdr = 0.0
    if "mdr_rate_pct" in df.columns:
        at_risk = fail_mask | rev_mask
        lost_mdr = float((df.loc[at_risk, "amount"] * df.loc[at_risk, "mdr_rate_pct"] / 100.0).sum())

    return {
        "total_transactions": total_txns,
        "successful_transactions": succ_cnt,
        "failed_transactions": fail_cnt,
        "reversed_transactions": rev_cnt,
        "pending_transactions": pend_cnt,
        "success_rate_pct": round(100.0 * succ_cnt / total_txns, 4),
        "failure_rate_pct": round(100.0 * fail_cnt / total_txns, 4),
        "reversal_rate_pct": round(100.0 * rev_cnt / total_txns, 4),
        "total_transaction_value": round(total_val, 2),
        "successful_transaction_value": round(succ_val, 2),
        "failed_transaction_value": round(fail_val, 2),
        "reversed_transaction_value": round(rev_val, 2),
        "average_transaction_value": round(float(df["amount"].mean()), 2),
        "median_transaction_value": round(float(df["amount"].median()), 2),
        "total_processing_fees": round(float(df["processing_fee_usd"].sum()), 2),
        "processed_refund_count": proc_ref_cnt,
        "total_refund_value": round(proc_ref_val, 2),
        "refund_rate_pct": round(100.0 * proc_ref_cnt / succ_cnt, 4) if succ_cnt else 0.0,
        "refund_value_rate_pct": round(100.0 * proc_ref_val / succ_val, 4) if succ_val else 0.0,
        "unique_customers": int(df["customer_id"].nunique()),
        "active_merchants": int(df["merchant_id"].nunique()),
        "estimated_lost_mdr_usd": round(lost_mdr, 2),
    }


def detect_statistical_anomalies(df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """
    Run interpretable, rule-based statistical anomaly detection methods:
      1. Category-adjusted IQR & Z-score extreme high-value outliers
      2. Customer high-velocity burst detection (3-hour rolling window >= 8 txns)
      3. Repeated failed payment attempts (1-hour rolling window >= 4 FAILED txns)
      4. Daily rolling 14-day failure-rate spike detection (rolling Z > 2.5)
      5. Transaction-level composite anomaly triage frame

    IMPORTANT: Flags indicate unusual statistical patterns for analyst review
    and MUST NOT be treated as confirmed fraud.
    """
    work = df.copy()
    work["transaction_timestamp"] = pd.to_datetime(work["transaction_timestamp"])

    # 1. Category-adjusted IQR & Z-score value anomalies
    cat_grp = work.groupby("merchant_category")["amount"]
    cat_mean = cat_grp.transform("mean")
    cat_std = cat_grp.transform("std").replace(0, np.nan)
    cat_q1 = cat_grp.transform(lambda s: s.quantile(0.25))
    cat_q3 = cat_grp.transform(lambda s: s.quantile(0.75))
    cat_iqr = cat_q3 - cat_q1

    work["cat_z_score"] = ((work["amount"] - cat_mean) / cat_std).fillna(0.0).round(2)
    work["cat_iqr_upper_fence"] = (cat_q3 + 3.0 * cat_iqr).round(2)
    work["flag_extreme_value"] = (work["cat_z_score"] > 4.0) & (work["amount"] > work["cat_iqr_upper_fence"])

    # 2. Customer-relative personal Z-score (> 4.5 SD above own history with >= 10 txns)
    cust_grp = work.groupby("customer_id")["amount"]
    cust_cnt = cust_grp.transform("count")
    cust_mean = cust_grp.transform("mean")
    cust_std = cust_grp.transform("std").replace(0, np.nan)
    work["personal_z_score"] = ((work["amount"] - cust_mean) / cust_std).fillna(0.0).round(2)
    work["flag_personal_value_spike"] = (cust_cnt >= 10) & (work["personal_z_score"] >= 4.5)

    # 3. High-velocity 3-hour rolling burst count per customer (explicit seconds — Pandas 2 & 3 safe!)
    work = work.sort_values(["customer_id", "transaction_timestamp"]).reset_index(drop=True)
    ts_sec = work["transaction_timestamp"].astype("datetime64[s]").astype("int64").values
    cust_ids = work["customer_id"].values
    window_3h_sec = 3 * 3600

    burst_counts = np.ones(len(work), dtype=int)
    # Process contiguous customer blocks quickly in NumPy
    change_idx = np.flatnonzero(np.concatenate(([True], cust_ids[1:] != cust_ids[:-1], [True])))
    for start, end in zip(change_idx[:-1], change_idx[1:]):
        if end - start >= 8:
            block_ts = ts_sec[start:end]
            left = np.searchsorted(block_ts, block_ts - window_3h_sec, side="left")
            burst_counts[start:end] = np.arange(end - start) - left + 1

    work["txns_in_3h_window"] = burst_counts
    work["flag_velocity_burst"] = work["txns_in_3h_window"] >= 8

    # 4. Repeated failed attempts in 1-hour rolling window per customer
    failed_idx = work.index[work["status"] == "FAILED"].values
    fail_1h_counts = np.zeros(len(work), dtype=int)
    if len(failed_idx) > 0:
        f_ts = ts_sec[failed_idx]
        f_cust = cust_ids[failed_idx]
        win_1h_sec = 3600
        f_chg = np.flatnonzero(np.concatenate(([True], f_cust[1:] != f_cust[:-1], [True])))
        f_res = np.ones(len(failed_idx), dtype=int)
        for s, e in zip(f_chg[:-1], f_chg[1:]):
            if e - s >= 4:
                b_ts = f_ts[s:e]
                left = np.searchsorted(b_ts, b_ts - win_1h_sec, side="left")
                f_res[s:e] = np.arange(e - s) - left + 1
        fail_1h_counts[failed_idx] = f_res

    work["failed_in_1h_window"] = fail_1h_counts
    work["flag_repeated_failures"] = work["failed_in_1h_window"] >= 4

    # Composite anomaly reason & score (interpretable count of triggered statistical rules)
    work["anomaly_flag_count"] = (
        work["flag_extreme_value"].astype(int)
        + work["flag_personal_value_spike"].astype(int)
        + work["flag_velocity_burst"].astype(int)
        + work["flag_repeated_failures"].astype(int)
    )
    work["is_statistically_unusual"] = work["anomaly_flag_count"] > 0

    def _label_reason(row: pd.Series) -> str:
        reasons = []
        if row["flag_extreme_value"]:
            reasons.append("Extreme Value (IQR+Z)")
        if row["flag_personal_value_spike"]:
            reasons.append("Personal Spend Spike")
        if row["flag_velocity_burst"]:
            reasons.append("High-Velocity Burst (3h)")
        if row["flag_repeated_failures"]:
            reasons.append("Repeated Failures (1h)")
        return " | ".join(reasons) if reasons else "Normal"

    flagged_txns = work.loc[work["is_statistically_unusual"]].copy()
    if len(flagged_txns) > 0:
        flagged_txns["anomaly_reasons"] = flagged_txns.apply(_label_reason, axis=1)
    else:
        flagged_txns["anomaly_reasons"] = pd.Series(dtype=str)

    # 5. Time-series rolling 14-day failure rate spike detection
    daily = (
        work.groupby(work["transaction_timestamp"].dt.floor("D"))
        .agg(
            daily_txns=("transaction_id", "count"),
            daily_value_usd=("amount", "sum"),
            failed_txns=("status", lambda s: int((s == "FAILED").sum())),
            failed_value_usd=("amount", lambda s: float(s[work.loc[s.index, "status"] == "FAILED"].sum())),
        )
        .reset_index()
        .rename(columns={"transaction_timestamp": "txn_date"})
    )
    daily["fail_rate_pct"] = (100.0 * daily["failed_txns"] / daily["daily_txns"]).round(2)
    daily["prior_14d_avg"] = daily["fail_rate_pct"].shift(1).rolling(14, min_periods=7).mean().round(2)
    daily["prior_14d_std"] = daily["fail_rate_pct"].shift(1).rolling(14, min_periods=7).std().round(3)
    daily["rolling_z_score"] = (
        (daily["fail_rate_pct"] - daily["prior_14d_avg"]) / daily["prior_14d_std"].replace(0, np.nan)
    ).round(2)
    daily["is_daily_spike"] = daily["rolling_z_score"] > 2.5

    # Summary tables for convenient reporting
    velocity_customers = (
        work.loc[work["flag_velocity_burst"]]
        .groupby("customer_id")
        .agg(
            peak_txns_in_3h=("txns_in_3h_window", "max"),
            flagged_txn_count=("transaction_id", "count"),
            total_flagged_value_usd=("amount", "sum"),
            customer_segment=("customer_segment", "first"),
        )
        .reset_index()
        .sort_values("peak_txns_in_3h", ascending=False)
    )

    repeated_fail_customers = (
        work.loc[work["flag_repeated_failures"]]
        .groupby("customer_id")
        .agg(
            peak_fails_in_1h=("failed_in_1h_window", "max"),
            flagged_failed_txns=("transaction_id", "count"),
            failed_value_usd=("amount", "sum"),
            primary_reason=("failure_reason", lambda s: s.mode().iat[0] if len(s.mode()) else "Unknown"),
        )
        .reset_index()
        .sort_values("peak_fails_in_1h", ascending=False)
    )

    return {
        "flagged_transactions": flagged_txns,
        "daily_timeseries": daily,
        "daily_spikes": daily.loc[daily["is_daily_spike"]].copy(),
        "velocity_customers": velocity_customers,
        "repeated_fail_customers": repeated_fail_customers,
    }


def export_dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize any analytical DataFrame cleanly to UTF-8 CSV bytes for downloads."""
    return df.to_csv(index=False).encode("utf-8")

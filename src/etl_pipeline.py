"""
PayPulse ETL & Data Quality Cleaning Pipeline.

Reads raw synthetic CSVs from data/raw/, detects and resolves:
  - Exact duplicate transactions and near-duplicate transaction_reference_id rows
  - Invalid / sentinel / negative transaction amounts
  - Out-of-window future timestamps
  - Whitespace and casing inconsistencies
  - Missing channels, device_types, and failure reasons (with attempt-log cross-check)
  - Duplicate refunds and inverted refund timestamps (completed_at < initiated_at)

Writes clean canonical datasets to data/processed/ (CSV + Parquet) and emits
a structured data_quality_audit.json report.
"""

from __future__ import annotations

import json
from typing import Dict

import numpy as np
import pandas as pd

from src.config import RAW_DATA_DIR, PROCESSED_DATA_DIR, DATE_START, DATE_END


CANONICAL_CHANNELS = {
    "mobile app (ios)": "Mobile App (iOS)",
    "mobile app (android)": "Mobile App (Android)",
    "web checkout": "Web Checkout",
    "pos terminal": "POS Terminal",
    "api / recurring": "API / Recurring",
}

CHANNEL_TO_DEFAULT_DEVICE = {
    "Mobile App (iOS)": "iOS",
    "Mobile App (Android)": "Android",
    "Web Checkout": "Desktop Web",
    "POS Terminal": "POS Hardware",
    "API / Recurring": "Server API",
    "Unknown Channel": "Unknown Device",
}


def clean_transactions(
    raw_tx: pd.DataFrame,
    attempts_df: pd.DataFrame,
) -> tuple[pd.DataFrame, Dict[str, int]]:
    df = raw_tx.copy()
    audit: Dict[str, int] = {"raw_row_count": int(len(df))}

    # 1. Normalize status & channel casing/whitespace BEFORE dedup so exact/near matches align
    orig_status = df["status"].astype(str)
    clean_status = orig_status.str.strip().str.upper()
    audit["standardized_status_rows"] = int((orig_status != clean_status).sum())
    df["status"] = clean_status

    # Normalize channel while preserving actual NaNs first
    has_channel = df["channel"].notna()
    raw_chan_norm = df.loc[has_channel, "channel"].astype(str).str.strip().str.lower()
    mapped_chan = raw_chan_norm.map(CANONICAL_CHANNELS).fillna(df.loc[has_channel, "channel"].astype(str).str.strip())
    audit["standardized_channel_rows"] = int((df.loc[has_channel, "channel"] != mapped_chan).sum())
    df.loc[has_channel, "channel"] = mapped_chan

    # 2. Remove exact duplicate rows (on full normalized transaction content)
    before = len(df)
    df = df.drop_duplicates(keep="first")
    audit["removed_exact_duplicates"] = int(before - len(df))

    # 3. Remove invalid / corrupt / sentinel amounts (<= 0 or >= 1,000,000 sentinel)
    invalid_amt_mask = df["amount"].isna() | (df["amount"] <= 0) | (df["amount"] >= 1_000_000)
    audit["removed_invalid_amount_rows"] = int(invalid_amt_mask.sum())
    df = df.loc[~invalid_amt_mask].copy()

    # 4. Remove out-of-window future/invalid timestamps
    ts = pd.to_datetime(df["transaction_timestamp"], errors="coerce")
    start_bound = pd.Timestamp(DATE_START + " 00:00:00")
    end_bound = pd.Timestamp(DATE_END + " 23:59:59")
    invalid_ts_mask = ts.isna() | (ts < start_bound) | (ts > end_bound)
    audit["removed_out_of_window_timestamps"] = int(invalid_ts_mask.sum())
    df = df.loc[~invalid_ts_mask].copy()

    # 5. Deduplicate near-duplicate webhook retries on transaction_reference_id
    # Prefer canonical TXN-00... IDs over TXN-DUP... IDs and keep earliest/cleanest record
    df["_is_dup_id"] = df["transaction_id"].str.startswith("TXN-DUP").astype(int)
    df = df.sort_values(["transaction_reference_id", "_is_dup_id", "transaction_id"])
    before_ref = len(df)
    df = df.drop_duplicates(subset=["transaction_reference_id"], keep="first")
    audit["removed_reference_id_duplicates"] = int(before_ref - len(df))
    df = df.drop(columns=["_is_dup_id"])

    # 6. Impute missing channels & device_types contextually (prefer keeping valid financial records!)
    miss_chan_mask = df["channel"].isna()
    audit["imputed_missing_channel"] = int(miss_chan_mask.sum())
    # Infer channel from device_type when available
    dev_to_chan = {
        "iOS": "Mobile App (iOS)",
        "Android": "Mobile App (Android)",
        "Desktop Web": "Web Checkout",
        "Mobile Web": "Web Checkout",
        "POS Hardware": "POS Terminal",
        "Server API": "API / Recurring",
    }
    inferred_chan = df.loc[miss_chan_mask, "device_type"].map(dev_to_chan).fillna("Web Checkout")
    df.loc[miss_chan_mask, "channel"] = inferred_chan

    miss_dev_mask = df["device_type"].isna()
    audit["imputed_missing_device_type"] = int(miss_dev_mask.sum())
    df.loc[miss_dev_mask, "device_type"] = (
        df.loc[miss_dev_mask, "channel"].map(CHANNEL_TO_DEFAULT_DEVICE).fillna("Unknown Device")
    )

    # 7. Impute missing failure_reason on FAILED/REVERSED rows by looking up final payment_attempt first
    need_fr = df["status"].isin(["FAILED", "REVERSED"]) & (
        df["failure_reason"].isna() | (df["failure_reason"].astype(str).str.strip() == "")
    )
    audit["imputed_missing_failure_reason"] = int(need_fr.sum())
    if need_fr.any():
        last_att_fr = (
            attempts_df.sort_values(["transaction_id", "attempt_number"])
            .groupby("transaction_id")["failure_reason"]
            .last()
        )
        recovered = df.loc[need_fr, "transaction_id"].map(last_att_fr).fillna("Unspecified Gateway Decline")
        df.loc[need_fr, "failure_reason"] = recovered

    # Ensure SUCCESS and PENDING have NULL failure_reason
    df.loc[df["status"].isin(["SUCCESS", "PENDING"]), "failure_reason"] = None

    # Sort cleanly by transaction_timestamp, transaction_id
    df = df.sort_values(["transaction_timestamp", "transaction_id"]).reset_index(drop=True)
    df["amount"] = df["amount"].round(2)
    df["processing_fee_usd"] = df["processing_fee_usd"].round(2)
    df["payment_method_id"] = df["payment_method_id"].astype(int)
    df["attempt_count"] = df["attempt_count"].astype(int)
    df["is_synthetic"] = True

    audit["clean_row_count"] = int(len(df))
    return df, audit


def clean_refunds(raw_refunds: pd.DataFrame, clean_tx: pd.DataFrame) -> tuple[pd.DataFrame, Dict[str, int]]:
    df = raw_refunds.copy()
    audit: Dict[str, int] = {"raw_refund_count": int(len(df))}

    # 1. Deduplicate exact & refund_id duplicates
    before = len(df)
    df = df.drop_duplicates(subset=["refund_id"], keep="first")
    audit["removed_duplicate_refunds"] = int(before - len(df))

    # 2. Enforce referential integrity against clean SUCCESS transactions
    valid_tx_map = clean_tx.set_index("transaction_id")["amount"]
    before_ri = len(df)
    df = df[df["transaction_id"].isin(valid_tx_map.index)].copy()
    audit["removed_orphan_refunds"] = int(before_ri - len(df))

    # 3. Fix inverted timestamps (completed_at < initiated_at)
    init_ts = pd.to_datetime(df["initiated_at"], errors="coerce")
    comp_ts = pd.to_datetime(df["completed_at"], errors="coerce")
    inverted = comp_ts.notna() & (comp_ts < init_ts)
    audit["fixed_inverted_refund_timestamps"] = int(inverted.sum())
    if inverted.any():
        orig_init_vals = df.loc[inverted, "initiated_at"].copy()
        df.loc[inverted, "initiated_at"] = df.loc[inverted, "completed_at"]
        df.loc[inverted, "completed_at"] = orig_init_vals

    # 4. Cap refund_amount at original transaction amount
    orig_amts = df["transaction_id"].map(valid_tx_map)
    over_mask = df["refund_amount"] > orig_amts
    audit["capped_excess_refund_amounts"] = int(over_mask.sum())
    if over_mask.any():
        df.loc[over_mask, "refund_amount"] = orig_amts[over_mask]

    df["refund_amount"] = df["refund_amount"].round(2)
    df = df.sort_values("refund_id").reset_index(drop=True)
    audit["clean_refund_count"] = int(len(df))
    return df, audit


def run_etl_pipeline() -> Dict[str, pd.DataFrame]:
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    print("[PayPulse ETL] Reading raw synthetic CSVs...")

    payment_methods = pd.read_csv(RAW_DATA_DIR / "payment_methods.csv")
    customers = pd.read_csv(RAW_DATA_DIR / "customers.csv")
    merchants = pd.read_csv(RAW_DATA_DIR / "merchants.csv")
    raw_tx = pd.read_csv(RAW_DATA_DIR / "transactions.csv", low_memory=False)
    attempts = pd.read_csv(RAW_DATA_DIR / "payment_attempts.csv", low_memory=False)
    raw_refunds = pd.read_csv(RAW_DATA_DIR / "refunds.csv")
    status_history = pd.read_csv(RAW_DATA_DIR / "transaction_status_history.csv", low_memory=False)

    clean_tx, tx_audit = clean_transactions(raw_tx, attempts)
    clean_rf, rf_audit = clean_refunds(raw_refunds, clean_tx)

    # Filter child tables strictly to clean transaction_ids for 100% FK integrity
    valid_ids = set(clean_tx["transaction_id"].values)
    attempts = attempts[attempts["transaction_id"].isin(valid_ids)].drop_duplicates(
        subset=["transaction_id", "attempt_number"], keep="first"
    ).reset_index(drop=True)
    status_history = status_history[status_history["transaction_id"].isin(valid_ids)].reset_index(drop=True)
    status_history["history_id"] = np.arange(1, len(status_history) + 1)

    cleaned = {
        "payment_methods": payment_methods,
        "customers": customers,
        "merchants": merchants,
        "transactions": clean_tx,
        "payment_attempts": attempts,
        "refunds": clean_rf,
        "transaction_status_history": status_history,
    }

    for name, df in cleaned.items():
        csv_path = PROCESSED_DATA_DIR / f"{name}.csv"
        pq_path = PROCESSED_DATA_DIR / f"{name}.parquet"
        df.to_csv(csv_path, index=False)
        df.to_parquet(pq_path, index=False)
        print(f"  -> Wrote processed/{name}.csv & .parquet ({len(df):,} rows)")

    full_audit = {
        "is_synthetic": True,
        "transactions_audit": tx_audit,
        "refunds_audit": rf_audit,
        "table_counts": {k: int(len(v)) for k, v in cleaned.items()},
    }
    audit_path = PROCESSED_DATA_DIR / "data_quality_audit.json"
    audit_path.write_text(json.dumps(full_audit, indent=2), encoding="utf-8")
    print(f"[PayPulse ETL] Complete! Audit saved to {audit_path}")
    return cleaned


if __name__ == "__main__":
    run_etl_pipeline()

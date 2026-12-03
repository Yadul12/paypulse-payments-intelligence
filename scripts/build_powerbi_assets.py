"""
PayPulse Power BI Star-Schema Dataset Exporter.

Exports 6 clean, Power BI-ready dimensional CSV files to powerbi/data/ from the
full 150,000-row cleaned PayPulse dataset:
  - Fact_Transactions.csv
  - Fact_Refunds.csv
  - Dim_Customer.csv
  - Dim_Merchant.csv
  - Dim_Payment_Method.csv
  - Dim_Date.csv
"""

from __future__ import annotations

import pandas as pd

from src.analytics_engine import load_processed_tables
from src.config import DATE_END, DATE_START, POWERBI_DATA_DIR


def build_dim_date() -> pd.DataFrame:
    dates = pd.date_range(DATE_START, DATE_END, freq="D")
    return pd.DataFrame(
        {
            "date_key": dates.strftime("%Y%m%d").astype(int),
            "full_date": dates.strftime("%Y-%m-%d"),
            "year": dates.year,
            "quarter": "Q" + dates.quarter.astype(str),
            "month_num": dates.month,
            "month_name": dates.month_name(),
            "month_short": dates.strftime("%b"),
            "year_month": dates.strftime("%Y-%m"),
            "year_month_sort": (dates.year * 100 + dates.month).astype(int),
            "week_of_year": dates.isocalendar().week.astype(int).values,
            "day_of_month": dates.day,
            "day_of_week_num": dates.day_of_week + 1,  # 1=Mon .. 7=Sun
            "day_name": dates.day_name(),
            "is_weekend": dates.day_of_week.isin([5, 6]),
            "is_payday_window": dates.day.isin([1, 2, 3, 15, 16]),
        }
    )


def export_powerbi_star_schema() -> None:
    POWERBI_DATA_DIR.mkdir(parents=True, exist_ok=True)
    tables = load_processed_tables()

    dim_date = build_dim_date()
    dim_customer = tables["customers"].copy()
    dim_customer["signup_date"] = pd.to_datetime(dim_customer["signup_date"]).dt.strftime("%Y-%m-%d")

    dim_merchant = tables["merchants"].copy()
    dim_merchant["onboarding_date"] = pd.to_datetime(dim_merchant["onboarding_date"]).dt.strftime("%Y-%m-%d")

    dim_pm = tables["payment_methods"].copy()

    tx = tables["transactions"].copy()
    ts = pd.to_datetime(tx["transaction_timestamp"])
    fact_transactions = pd.DataFrame(
        {
            "transaction_id": tx["transaction_id"],
            "transaction_reference_id": tx["transaction_reference_id"],
            "date_key": ts.dt.strftime("%Y%m%d").astype(int),
            "transaction_timestamp": ts.dt.strftime("%Y-%m-%d %H:%M:%S"),
            "hour_of_day": ts.dt.hour,
            "customer_id": tx["customer_id"],
            "merchant_id": tx["merchant_id"],
            "payment_method_id": tx["payment_method_id"].astype(int),
            "amount": tx["amount"].round(2),
            "processing_fee_usd": tx["processing_fee_usd"].round(2),
            "currency": tx["currency"],
            "status": tx["status"],
            "failure_reason": tx["failure_reason"].fillna(""),
            "channel": tx["channel"],
            "device_type": tx["device_type"],
            "gateway_provider": tx["gateway_provider"],
            "attempt_count": tx["attempt_count"].astype(int),
            "is_success": (tx["status"] == "SUCCESS").astype(int),
            "is_failed": (tx["status"] == "FAILED").astype(int),
            "is_reversed": (tx["status"] == "REVERSED").astype(int),
            "is_pending": (tx["status"] == "PENDING").astype(int),
            "is_synthetic": True,
        }
    )

    rf = tables["refunds"].copy()
    tx_lookup = tx.set_index("transaction_id")[
        ["customer_id", "merchant_id", "payment_method_id", "transaction_timestamp"]
    ]
    rf = rf.join(tx_lookup, on="transaction_id", how="left")
    rf_init = pd.to_datetime(rf["initiated_at"])
    rf_comp = pd.to_datetime(rf["completed_at"])
    rf_tx_ts = pd.to_datetime(rf["transaction_timestamp"])
    turnaround_hrs = ((rf_comp - rf_init).dt.total_seconds() / 3600.0).round(2)

    fact_refunds = pd.DataFrame(
        {
            "refund_id": rf["refund_id"],
            "transaction_id": rf["transaction_id"],
            "refund_date_key": rf_init.dt.strftime("%Y%m%d").astype(int),
            "txn_date_key": rf_tx_ts.dt.strftime("%Y%m%d").astype(int),
            "customer_id": rf["customer_id"],
            "merchant_id": rf["merchant_id"],
            "payment_method_id": rf["payment_method_id"].astype(int),
            "refund_amount": rf["refund_amount"].round(2),
            "refund_type": rf["refund_type"],
            "refund_reason": rf["refund_reason"],
            "refund_status": rf["refund_status"],
            "initiated_at": rf_init.dt.strftime("%Y-%m-%d %H:%M:%S"),
            "completed_at": rf_comp.dt.strftime("%Y-%m-%d %H:%M:%S").fillna(""),
            "turnaround_hours": turnaround_hrs,
            "is_processed": (rf["refund_status"] == "PROCESSED").astype(int),
        }
    )

    outputs = {
        "Dim_Date.csv": dim_date,
        "Dim_Customer.csv": dim_customer,
        "Dim_Merchant.csv": dim_merchant,
        "Dim_Payment_Method.csv": dim_pm,
        "Fact_Transactions.csv": fact_transactions,
        "Fact_Refunds.csv": fact_refunds,
    }
    for fname, df in outputs.items():
        path = POWERBI_DATA_DIR / fname
        df.to_csv(path, index=False)
        print(f"  -> Wrote powerbi/data/{fname:<24} ({len(df):,} rows)")


if __name__ == "__main__":
    export_powerbi_star_schema()

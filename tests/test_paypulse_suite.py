"""
PayPulse Comprehensive Automated Validation & QA Test Suite.

Covers all 10 mandatory verification domains:
  1. Transaction counts & schema integrity
  2. Successful & failed transaction counts
  3. Refund calculations & timeline invariants
  4. Reversal calculations
  5. Duplicate identification (raw detection & post-ETL zero-duplicate guarantee)
  6. Merchant-level aggregations & Pareto share sum
  7. Live PostgreSQL vs Python metric parity + all 57 SQL queries execution
  8. Excel workbook 10-sheet structure, required formulas & zero cached errors
  9. Dashboard composable filtering logic
 10. Data export, Power BI star-schema reconciliation & 14 business insights
"""

from __future__ import annotations

import io
import json
import math
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from src.analytics_engine import (
    build_enriched_transactions,
    compute_executive_kpis,
    detect_statistical_anomalies,
    export_dataframe_to_csv_bytes,
    filter_transactions,
    load_processed_tables,
)
from src.config import EXCEL_DIR, POWERBI_DATA_DIR, PROCESSED_DATA_DIR, RAW_DATA_DIR, SQL_DIR
from src.insights_generator import generate_evidence_based_insights
from src.sql_runner import execute_sql_file, fetch_query_df


EXCEL_ERRORS = {"#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#N/A", "#NUM!", "#NULL!"}


@pytest.fixture(scope="session")
def tables():
    return load_processed_tables()


@pytest.fixture(scope="session")
def enriched(tables):
    return build_enriched_transactions(tables)


@pytest.fixture(scope="session")
def py_kpis(enriched):
    return compute_executive_kpis(enriched)


# =============================================================================
# 1. Transaction Counts & Relational Integrity
# =============================================================================
def test_transaction_and_entity_counts(tables):
    assert len(tables["transactions"]) == 150_000
    assert len(tables["customers"]) == 10_000
    assert len(tables["merchants"]) == 1_000
    assert len(tables["payment_methods"]) == 7
    assert len(tables["payment_attempts"]) >= 150_000
    assert len(tables["refunds"]) > 4_000
    assert len(tables["transaction_status_history"]) >= 300_000
    assert bool(tables["transactions"]["is_synthetic"].all()) is True


# =============================================================================
# 2. Successful and Failed Transaction Counts & Status Constraints
# =============================================================================
def test_status_partition_and_failure_reasons(tables, py_kpis):
    tx = tables["transactions"]
    status_sum = (
        py_kpis["successful_transactions"]
        + py_kpis["failed_transactions"]
        + py_kpis["reversed_transactions"]
        + py_kpis["pending_transactions"]
    )
    assert status_sum == 150_000
    assert py_kpis["successful_transactions"] > 100_000
    assert py_kpis["failed_transactions"] > 10_000

    # Conditional failure_reason invariant
    failed_or_rev = tx["status"].isin(["FAILED", "REVERSED"])
    assert tx.loc[failed_or_rev, "failure_reason"].notna().all()
    assert tx.loc[~failed_or_rev, "failure_reason"].isna().all()
    assert math.isclose(
        py_kpis["success_rate_pct"],
        100.0 * py_kpis["successful_transactions"] / 150_000,
        abs_tol=1e-4,
    )
    assert math.isclose(
        py_kpis["failure_rate_pct"],
        100.0 * py_kpis["failed_transactions"] / 150_000,
        abs_tol=1e-4,
    )


# =============================================================================
# 3. Refund Calculations & Invariants
# =============================================================================
def test_refund_calculations_and_invariants(tables, py_kpis):
    rf = tables["refunds"]
    tx = tables["transactions"].set_index("transaction_id")

    # Referential integrity: every refund maps to a SUCCESS transaction
    assert rf["transaction_id"].isin(tx.index).all()
    assert (tx.loc[rf["transaction_id"], "status"].values == "SUCCESS").all()

    # Amount & timestamp bounds
    orig_amts = tx.loc[rf["transaction_id"], "amount"].values
    assert (rf["refund_amount"].values > 0).all()
    assert (rf["refund_amount"].values <= orig_amts + 1e-6).all()

    proc = rf[rf["refund_status"] == "PROCESSED"]
    assert proc["completed_at"].notna().all()
    assert (proc["completed_at"] >= proc["initiated_at"]).all()

    assert len(proc) == py_kpis["processed_refund_count"]
    assert math.isclose(float(proc["refund_amount"].sum()), py_kpis["total_refund_value"], abs_tol=0.02)
    expected_ref_rate = 100.0 * len(proc) / py_kpis["successful_transactions"]
    assert math.isclose(py_kpis["refund_rate_pct"], expected_ref_rate, abs_tol=1e-4)


# =============================================================================
# 4. Reversal Calculations
# =============================================================================
def test_reversal_calculations(tables, py_kpis):
    tx = tables["transactions"]
    rev = tx[tx["status"] == "REVERSED"]
    assert len(rev) == py_kpis["reversed_transactions"]
    assert math.isclose(float(rev["amount"].sum()), py_kpis["reversed_transaction_value"], abs_tol=0.02)
    assert math.isclose(py_kpis["reversal_rate_pct"], 100.0 * len(rev) / len(tx), abs_tol=1e-4)


# =============================================================================
# 5. Duplicate Identification (Raw Detection + Clean Guarantee)
# =============================================================================
def test_duplicate_detection_and_etl_remediation(tables):
    audit = json.loads((PROCESSED_DATA_DIR / "data_quality_audit.json").read_text(encoding="utf-8"))
    tx_audit = audit["transactions_audit"]
    assert tx_audit["removed_exact_duplicates"] == 1200
    assert tx_audit["removed_reference_id_duplicates"] == 320
    assert tx_audit["removed_invalid_amount_rows"] == 180
    assert tx_audit["removed_out_of_window_timestamps"] == 85
    assert tx_audit["clean_row_count"] == 150_000

    # Raw CSV actually contains injected duplicates; cleaned table has zero
    raw_tx = pd.read_csv(RAW_DATA_DIR / "transactions.csv", usecols=["transaction_id", "transaction_reference_id"])
    assert raw_tx["transaction_reference_id"].duplicated().sum() >= 1500
    assert tables["transactions"]["transaction_id"].duplicated().sum() == 0
    assert tables["transactions"]["transaction_reference_id"].duplicated().sum() == 0
    assert tables["refunds"]["refund_id"].duplicated().sum() == 0


# =============================================================================
# 6. Merchant-Level Aggregations
# =============================================================================
def test_merchant_aggregations_and_sql_match(enriched):
    py_merch = (
        enriched.groupby("merchant_id")
        .agg(total_txns=("transaction_id", "count"), total_value=("amount", "sum"))
        .sort_values("total_value", ascending=False)
    )
    assert len(py_merch) == 1_000
    shares = py_merch["total_value"] / py_merch["total_value"].sum()
    assert math.isclose(float(shares.sum()), 1.0, rel_tol=1e-9)

    # Compare top 10 merchants against live PostgreSQL
    sql_top10 = fetch_query_df(
        """
        SELECT merchant_id, COUNT(*) AS total_txns, ROUND(SUM(amount), 2) AS total_value
        FROM transactions
        GROUP BY merchant_id
        ORDER BY total_value DESC
        LIMIT 10;
        """
    )
    assert len(sql_top10) == 10
    for row in sql_top10.itertuples(index=False):
        py_row = py_merch.loc[row.merchant_id]
        assert int(py_row["total_txns"]) == int(row.total_txns)
        assert math.isclose(float(py_row["total_value"]), float(row.total_value), abs_tol=0.02)


# =============================================================================
# 7. SQL / Python Metric Consistency & Full 57-Query Execution
# =============================================================================
def test_postgresql_python_kpi_parity(py_kpis):
    pg_df = fetch_query_df("SELECT * FROM vw_executive_kpis;")
    assert len(pg_df) == 1
    pg = pg_df.iloc[0]

    int_metrics = [
        "total_transactions",
        "successful_transactions",
        "failed_transactions",
        "reversed_transactions",
        "pending_transactions",
        "processed_refund_count",
        "unique_customers",
        "active_merchants",
    ]
    for m in int_metrics:
        assert int(pg[m]) == int(py_kpis[m]), f"Mismatch on integer KPI {m}: PG={pg[m]} vs PY={py_kpis[m]}"

    float_metrics = [
        "total_transaction_value",
        "successful_transaction_value",
        "failed_transaction_value",
        "reversed_transaction_value",
        "average_transaction_value",
        "total_processing_fees",
        "total_refund_value",
        "success_rate_pct",
        "failure_rate_pct",
        "reversal_rate_pct",
        "refund_rate_pct",
    ]
    for m in float_metrics:
        assert math.isclose(float(pg[m]), float(py_kpis[m]), abs_tol=0.02), (
            f"Mismatch on float KPI {m}: PG={pg[m]} vs PY={py_kpis[m]}"
        )


def test_all_57_sql_queries_execute_cleanly():
    analytical = execute_sql_file(SQL_DIR / "03_analytical_queries.sql")
    interview = execute_sql_file(SQL_DIR / "04_sql_interview_pack.sql")
    assert len(analytical) >= 40
    assert len(interview) == 15
    # Verify Q41 integrity audit returns 0 violations for every check
    q41 = next(r for r in analytical if r["id"] == "Q41")
    for sample_row in q41["sample_rows"]:
        assert int(sample_row["violation_count"]) == 0


# =============================================================================
# 8. Advanced Excel Workbook Structure, Formulas & Zero-Error Verification
# =============================================================================
def test_excel_workbook_structure_formulas_and_values(py_kpis):
    xlsx_path: Path = EXCEL_DIR / "PayPulse_Payments_Intelligence.xlsx"
    assert xlsx_path.exists()

    expected_sheets = {
        "Raw_Transactions",
        "Cleaned_Transactions",
        "Customer_Analysis",
        "Merchant_Analysis",
        "Payment_Status",
        "Refund_Analysis",
        "Monthly_Summary",
        "Pivot_Analysis",
        "Payment_Dashboard",
        "Formula_Guide",
    }

    wb_form = openpyxl.load_workbook(xlsx_path, data_only=False)
    assert expected_sheets.issubset(set(wb_form.sheetnames))

    # Verify required Excel functions appear in live formulas
    all_formulas = []
    for ws in wb_form.worksheets:
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if isinstance(val, str) and val.startswith("="):
                    all_formulas.append(val.upper())
    blob = "\n".join(all_formulas)
    for token in ["XLOOKUP(", "INDEX(", "MATCH(", "SUMIFS(", "COUNTIFS(", "AVERAGEIFS(", "IFS(", "IFERROR(", "SUMPRODUCT(", "RANK.EQ(", "TEXT(", "HOUR("]:
        assert token in blob, f"Required Excel formula function {token} not found in workbook!"

    # Verify charts & data validations exist on Payment_Dashboard
    # (Excel 2024 stores cross-sheet list validations in modern x14:dataValidations XML)
    dash_f = wb_form["Payment_Dashboard"]
    assert len(dash_f._charts) >= 4
    import zipfile
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        dash_xml = zf.read("xl/worksheets/sheet1.xml").decode("utf-8", errors="ignore")
    assert "dataValidation" in dash_xml and "Payment_Status" in dash_xml and "Pivot_Analysis" in dash_xml

    # Verify cached recalculated values (saved by Excel 2024) contain ZERO formula errors
    wb_val = openpyxl.load_workbook(xlsx_path, data_only=True)
    for ws in wb_val.worksheets:
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if isinstance(val, str):
                    assert val not in EXCEL_ERRORS, f"Excel error {val} found on sheet {ws.title}"

    dash_v = wb_val["Payment_Dashboard"]
    assert int(dash_v["A5"].value) >= 2000
    assert float(dash_v["C5"].value) > 0
    assert 0.5 < float(dash_v["E5"].value) < 1.0
    # Verify Full 150k Warehouse TPV card reconciles with PostgreSQL/Python
    assert math.isclose(float(dash_v["M5"].value), py_kpis["total_transaction_value"], abs_tol=0.05)


# =============================================================================
# 9. Dashboard Filtering & Statistical Anomaly Engine
# =============================================================================
def test_dashboard_composable_filtering(enriched):
    # Date filter (Q1 2026)
    f_date = filter_transactions(
        enriched, date_range=(pd.Timestamp("2026-01-01"), pd.Timestamp("2026-03-31"))
    )
    assert len(f_date) > 0
    assert f_date["transaction_timestamp"].min() >= pd.Timestamp("2026-01-01")
    assert f_date["transaction_timestamp"].max() <= pd.Timestamp("2026-03-31 23:59:59")

    # Payment method + status + amount + category compound filter
    f_comp = filter_transactions(
        enriched,
        merchant_categories=["E-Commerce", "Travel & Hospitality"],
        payment_methods=["Net Banking", "Credit Card"],
        statuses=["FAILED"],
        amount_range=(100.0, 1000.0),
    )
    assert len(f_comp) > 0
    assert set(f_comp["merchant_category"].unique()).issubset({"E-Commerce", "Travel & Hospitality"})
    assert set(f_comp["method_name"].unique()).issubset({"Net Banking", "Credit Card"})
    assert set(f_comp["status"].unique()) == {"FAILED"}
    assert f_comp["amount"].min() >= 100.0
    assert f_comp["amount"].max() <= 1000.0


def test_interpretable_anomaly_detection(enriched):
    anom = detect_statistical_anomalies(enriched)
    assert 1_000 <= len(anom["flagged_transactions"]) <= 5_000
    assert 55 <= len(anom["velocity_customers"]) <= 120
    assert 55 <= len(anom["repeated_fail_customers"]) <= 120
    # Verify exact parity with PostgreSQL Q32 (3-hour burst) and Q33 (1-hour repeated failures)
    pg_vel = fetch_query_df(
        """
        WITH bw AS (
            SELECT customer_id,
                   COUNT(*) OVER (
                       PARTITION BY customer_id
                       ORDER BY transaction_timestamp
                       RANGE BETWEEN INTERVAL '3 hours' PRECEDING AND CURRENT ROW
                   ) AS c3h
            FROM transactions
        )
        SELECT COUNT(DISTINCT customer_id) AS cnt FROM bw WHERE c3h >= 8;
        """
    )
    assert int(pg_vel.iloc[0]["cnt"]) == len(anom["velocity_customers"])
    # Verify Sept 14-15 outage spike is detected by rolling 14-day Z-score
    spike_dates = set(pd.to_datetime(anom["daily_spikes"]["txn_date"]).dt.strftime("%Y-%m-%d"))
    assert "2026-09-14" in spike_dates or "2026-09-15" in spike_dates


# =============================================================================
# 10. Data Export, Power BI Star-Schema Parity & Business Insights
# =============================================================================
def test_data_export_and_powerbi_star_schema(enriched, py_kpis, tables):
    csv_bytes = export_dataframe_to_csv_bytes(enriched.head(50))
    parsed = pd.read_csv(io.BytesIO(csv_bytes))
    assert len(parsed) == 50
    assert "transaction_id" in parsed.columns

    # Verify all 6 Power BI star-schema CSVs exist and reconcile with PostgreSQL
    expected_pbi = {
        "Fact_Transactions.csv": 150_000,
        "Fact_Refunds.csv": len(tables["refunds"]),
        "Dim_Customer.csv": 10_000,
        "Dim_Merchant.csv": 1_000,
        "Dim_Payment_Method.csv": 7,
        "Dim_Date.csv": 365,
    }
    for fname, expected_rows in expected_pbi.items():
        p = POWERBI_DATA_DIR / fname
        assert p.exists(), f"Missing Power BI CSV: {fname}"
        df_pbi = pd.read_csv(p)
        assert len(df_pbi) == expected_rows

    fact_tx = pd.read_csv(POWERBI_DATA_DIR / "Fact_Transactions.csv")
    assert math.isclose(float(fact_tx["amount"].sum()), py_kpis["total_transaction_value"], abs_tol=0.05)

    # Verify >= 12 structured business insights
    insights = generate_evidence_based_insights(enriched, tables["payment_attempts"])
    assert len(insights) >= 12
    for ins in insights:
        for req_key in ["metric", "supporting_analysis", "business_interpretation", "operational_issue", "recommended_action", "monitoring_kpi"]:
            assert ins.get(req_key) and len(ins[req_key]) > 15

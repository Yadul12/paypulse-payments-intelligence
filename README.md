# PayPulse – Digital Payments & Transaction Intelligence Platform

[![Live Static Workbench (GitHub Pages)](https://img.shields.io/badge/Static_Workbench-GitHub_Pages-06B6D4?style=flat-square&logo=github)](https://yadul12.github.io/paypulse-payments-intelligence/)

> **Permanent Static Workbench (GitHub Pages):** https://yadul12.github.io/paypulse-payments-intelligence/ *(Pre-computed static HTML/Chart.js/JSON snapshot built via `build_static_site.py` & GitHub Actions — zero backend required)*

**PayPulse** is an end-to-end fintech payments analytics platform built with **PostgreSQL 16**, **Python (Pandas / NumPy / SciPy / Statsmodels / Plotly)**, **Jupyter Notebook**, **Advanced Excel (30,718 live formulas)**, **Power BI (Star Schema & DAX)**, and **Streamlit (9-page interactive BI dashboard)**.

> **Synthetic Dataset & Governance Notice**: All records in PayPulse are **100% synthetically generated** (`seed=42`, covering 12 complete calendar months from `2025-12-01` through `2026-11-30`). Statistical anomaly flags (IQR, Z-score, rolling baselines, velocity bursts, and repeated failure streaks) surface **unusual patterns for analyst triage** and must **never** be interpreted as confirmed fraud cases.

---

## Executive KPI Snapshot (Single Source of Truth)

Verified with **0.00% discrepancy** across PostgreSQL `vw_executive_kpis`, Python `analytics_engine.py`, Power BI DAX `_Measures`, and the Excel Warehouse Reconciliation sheet:

| Metric | Verified Value | Operational Context |
|---|---:|---|
| **Cleaned Transactions** | **150,000** | Cleaned from `151,785` raw records (`1,785` duplicates/defects resolved) |
| **Attempted Payment Value (TPV)** | **$26,288,475.71** | 12 months across 7 rails, 5 channels, 10 verticals |
| **Settled Payment Value** | **$22,189,208.06** | `127,398` `SUCCESS` transactions |
| **Payment Success Rate** | **84.93%** | 95% CI: `84.75% – 85.11%` |
| **Payment Failure Rate** | **12.69%** | `19,036` `FAILED` transactions (`$3,501,433.74` lost demand) |
| **Reversal Rate** | **1.92%** | `2,876` `REVERSED` transactions (`$477,559.16`) |
| **Processed Refund Rate** | **3.90%** | `4,964` refunds (`$943,076.26`; `4.25%` of settled TPV) |
| **Average / Median Ticket** | **$175.26 / $90.96** | Right-skewed log-normal multi-vertical distribution |
| **Active Customers / Merchants** | **9,737 / 1,000** | Out of `10,000` registered accounts & `1,000` onboarded merchants |

---

## Platform Architecture & Relational ER Model

![PayPulse Platform Architecture](docs/diagrams/architecture.png)

![PayPulse 7-Table PostgreSQL ER Diagram](docs/diagrams/er_diagram.png)

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/ER_DIAGRAM.md`](docs/ER_DIAGRAM.md), and [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) for complete schema definitions, constraints, indexes, and raw-to-clean ETL remediation rules.

---

## Live Streamlit Dashboard Previews (9 Pages)

| Executive Overview | Payment Success & Failure |
|---|---|
| ![Executive Overview](docs/screenshots/01_executive_overview.png) | ![Payment Success & Failure](docs/screenshots/02_payment_success_failure.png) |

| Interpretable Anomaly Monitoring (Non-Fraud Triage) |
|---|
| ![Anomaly Monitoring](docs/screenshots/03_anomaly_monitoring.png) |

---

## Product Deliverables

| Component | Location | Highlights |
|---|---|---|
| **Synthetic Data & ETL Pipeline** | [`src/data_generator.py`](src/data_generator.py), [`src/etl_pipeline.py`](src/etl_pipeline.py) | Deterministic 7-table generator (`151,785` raw → `150,000` clean txns, `189,102` attempts, `5,423` refunds, `435,238` status transitions) + JSON data quality audit |
| **PostgreSQL 16 Warehouse** | [`sql/01_schema.sql`](sql/01_schema.sql), [`sql/02_views.sql`](sql/02_views.sql), [`src/db_loader.py`](src/db_loader.py) | 7 normalized tables, PK/FK/CHECK/UNIQUE constraints, 20 B-tree & partial indexes, high-speed `COPY` loader |
| **42 Analytical SQL Queries** | [`sql/03_analytical_queries.sql`](sql/03_analytical_queries.sql) | CTEs, multi-table joins, window functions (`ROW_NUMBER`, `RANK`, `DENSE_RANK`, `LAG`, `LEAD`), rolling 7d/30d averages, running totals, Pareto, RFM, cohorts, anomalies |
| **15 Senior SQL Interview Queries** | [`sql/04_sql_interview_pack.sql`](sql/04_sql_interview_pack.sql), [`docs/SQL_INTERVIEW_GUIDE.md`](docs/SQL_INTERVIEW_GUIDE.md) | Gaps & islands failure streaks, Pareto 50% threshold, 30-min recovery attribution, NDR, HHI concentration, latency deciles, smart-routing simulation |
| **Python Analytics Notebook** | [`notebooks/paypulse_payments_analytics.ipynb`](notebooks/paypulse_payments_analytics.ipynb) | Fully executed 35-cell analytical story: validation, missingness, duplicates, EDA, Chi-square & Mann-Whitney U tests, ADF stationarity, correlations, 6 interpretable anomaly detectors |
| **10-Sheet Advanced Excel Workbook** | [`excel/PayPulse_Payments_Intelligence.xlsx`](excel/PayPulse_Payments_Intelligence.xlsx) | `30,718` live formulas (`XLOOKUP`, `INDEX-MATCH`, `SUMIFS`, `COUNTIFS`, `AVERAGEIFS`, `IF`, `IFS`, `IFERROR`, `SUMPRODUCT`, `RANK.EQ`, `TEXT`, Date/Time), Data Validation dropdowns, Conditional Formatting, 4 charts — recalculated & verified with **0 errors** in Microsoft Excel 2024 |
| **Power BI Star Schema & DAX** | [`powerbi/data/`](powerbi/data/), [`powerbi/dax_measures.dax`](powerbi/dax_measures.dax), [`powerbi/POWER_BI_IMPLEMENTATION_GUIDE.md`](powerbi/POWER_BI_IMPLEMENTATION_GUIDE.md) | 6 star-schema CSVs (`Fact_Transactions`, `Fact_Refunds`, `Dim_Customer`, `Dim_Merchant`, `Dim_Payment_Method`, `Dim_Date`), 25+ DAX measures, 5-page BI design blueprint |
| **9-Page Streamlit App** | [`streamlit_app.py`](streamlit_app.py), [`app_pages/`](app_pages/) | Global filters (Date, Merchant Category/Tier/ID, Payment Method, Status, Amount, Channel, Segment), Plotly interactive visuals, CSV report downloads |
| **14 Executive Insights** | [`docs/EXECUTIVE_INSIGHTS_REPORT.md`](docs/EXECUTIVE_INSIGHTS_REPORT.md) | Structured Metric → Supporting Analysis → Interpretation → Operational Issue → Action → Target KPI |
| **Automated QA Test Suite** | [`tests/test_paypulse_suite.py`](tests/test_paypulse_suite.py) | Verifies counts, refunds, reversals, duplicates, merchant aggregations, live PostgreSQL vs Python parity, all 57 SQL queries, Excel 0-error check, filtering, and exports |

---

## Quickstart

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env

# 2. Start PostgreSQL 16 (via Docker Compose or local PostgreSQL service)
docker compose up -d postgres

# 3. Run complete data pipeline, PostgreSQL load, SQL verification & tests
.\.venv\Scripts\python.exe -m src.data_generator
.\.venv\Scripts\python.exe -m src.etl_pipeline
.\.venv\Scripts\python.exe -m src.db_loader
.\.venv\Scripts\python.exe -m src.sql_runner
.\.venv\Scripts\pytest.exe -v

# 4. Launch the 9-page Streamlit dashboard
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

Full step-by-step setup details live in [`docs/SETUP_GUIDE.md`](docs/SETUP_GUIDE.md).

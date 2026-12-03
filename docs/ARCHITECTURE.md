# PayPulse – Platform Architecture

![PayPulse Platform Architecture](diagrams/architecture.png)

## End-to-End Pipeline Flow

```mermaid
flowchart LR
    A["Synthetic Data Generator<br/>(src/data_generator.py)"] --> B["Raw Landing Zone<br/>(data/raw/*.csv)<br/>151,785 txns + defects"]
    B --> C["ETL & Data Quality Engine<br/>(src/etl_pipeline.py)<br/>Dedup, Impute, Audit"]
    C --> D["Canonical Processed Store<br/>(data/processed/*.parquet & .csv)<br/>150,000 Clean Txns"]

    D --> E["PostgreSQL 16 Warehouse<br/>7 Tables · 20 Indexes · 2 Views<br/>42 Analytical + 15 Interview SQL"]
    D --> F["Python Analytics & Anomaly Engine<br/>(src/analytics_engine.py)<br/>6 Interpretable Statistical Detectors"]

    E --> G["Jupyter Analytics Notebook<br/>(notebooks/paypulse_payments_analytics.ipynb)"]
    E --> H["10-Sheet Excel Workbook<br/>(excel/PayPulse_Payments_Intelligence.xlsx)<br/>30,718 Live Formulas"]
    E --> I["Power BI Star Schema & DAX<br/>(powerbi/data/*.csv + dax_measures.dax)"]
    F --> J["9-Page Streamlit + Plotly App<br/>(streamlit_app.py + app_pages/)"]
    E --> K["Pytest Automated QA Suite<br/>(tests/)<br/>SQL/Python/Excel/UI Parity"]
    F --> K
```

## Architectural Principles

1. **Single Source of Truth**: Every KPI (`Success Rate`, `Failure Rate`, `Reversal Rate`, `Refund Rate`, `Attempted TPV`, `Settled TPV`) is mathematically aligned across PostgreSQL `vw_executive_kpis`, Python `compute_executive_kpis()`, Power BI DAX `_Measures`, and the Excel Reconciliation Block, continuously verified by automated pytest assertions.
2. **Separation of Raw vs. Processed Layers**: Intentional ingestion defects (exact duplicates, near-duplicate webhook retries, negative/sentinel amounts, clock-skew timestamps, casing inconsistencies, missing operational metadata, and inverted refund timestamps) live transparently in `data/raw/` and are audibly resolved in `src/etl_pipeline.py` with JSON telemetry (`data/processed/data_quality_audit.json`).
3. **Interpretable Risk & Anomaly Analytics**: All anomaly monitoring relies on auditable statistical primitives (IQR, Z-score, rolling 14-day process baselines, 3-hour velocity bursts, and 1-hour failure streaks) with clear operational triage guidance and zero conflation with confirmed fraud.
4. **Reproducible Multi-Surface Delivery**: The entire stack — synthetic generation, ETL, PostgreSQL schema + COPY load, 57 SQL queries, executed Jupyter notebook, 10-sheet Excel workbook, 6 Power BI CSVs, and 9-page Streamlit application — builds deterministically from `seed=42`.

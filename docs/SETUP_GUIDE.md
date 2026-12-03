# PayPulse – Complete Setup & Execution Guide

## Prerequisites
- **Python 3.11+** (verified on Python 3.14.7)
- **PostgreSQL 16+** (via Docker Compose **or** local/portable PostgreSQL 16 installation)
- **Microsoft Excel** (optional — only needed to open/recalculate the generated `.xlsx` interactively)
- **Power BI Desktop** (optional — to import `powerbi/data/*.csv` and `powerbi/dax_measures.dax`)

---

## 1. Clone & Virtual Environment Setup

```powershell
cd C:\Users\jainy\.gemini\antigravity\scratch\paypulse
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
```

---

## 2. Database Configuration (PostgreSQL 16)

### Option A — Docker Compose (Recommended for Teams)
```powershell
docker compose up -d postgres
```
This automatically provisions database `paypulse` with credentials from `.env` (`paypulse_user` / `paypulse_pass` on port `5432`) and initializes `sql/01_schema.sql`.

### Option B — Local / Portable PostgreSQL 16
Ensure PostgreSQL is running on `localhost:5432`, then create the role and database:
```sql
CREATE ROLE paypulse_user WITH LOGIN PASSWORD 'paypulse_pass' SUPERUSER;
CREATE DATABASE paypulse OWNER paypulse_user;
```
Update `.env` if using custom host, port, or credentials.

---

## 3. Reproducible End-to-End Pipeline Execution

Run every stage sequentially using the project virtual environment:

```powershell
# Stage 1: Generate 100% synthetic raw dataset (151,785 raw txns + defects)
.\.venv\Scripts\python.exe -m src.data_generator

# Stage 2: Run ETL cleaning, deduplication, imputation & audit report (150,000 clean txns)
.\.venv\Scripts\python.exe -m src.etl_pipeline

# Stage 3: Apply PostgreSQL schema + views & bulk COPY load all 7 tables (~13s)
.\.venv\Scripts\python.exe -m src.db_loader

# Stage 4: Execute & verify all 42 analytical + 15 senior SQL interview queries
.\.venv\Scripts\python.exe -m src.sql_runner

# Stage 5: Build & execute the full Python analytics Jupyter notebook
.\.venv\Scripts\python.exe -m scripts.build_notebook
.\.venv\Scripts\jupyter.exe nbconvert --to notebook --execute --inplace notebooks\paypulse_payments_analytics.ipynb

# Stage 6: Generate the 10-sheet Advanced Excel workbook (30,718 live formulas)
.\.venv\Scripts\python.exe -m scripts.build_excel_workbook
# Optional (Windows with Excel installed): recalculate & verify 0 formula errors
powershell -ExecutionPolicy Bypass -File scripts\validate_excel_com.ps1

# Stage 7: Export all 6 Power BI star-schema CSVs
.\.venv\Scripts\python.exe -m scripts.build_powerbi_assets

# Stage 8: Generate Architecture/ER diagrams & Executive Insights Report
.\.venv\Scripts\python.exe -m scripts.generate_docs_and_diagrams

# Stage 9: Run full automated test & parity validation suite
.\.venv\Scripts\pytest.exe -v

# Stage 10: Launch the 9-page Streamlit Payments Intelligence Dashboard
.\.venv\Scripts\streamlit.exe run streamlit_app.py
```

Open `http://localhost:8501` in your browser to explore the interactive PayPulse dashboard.

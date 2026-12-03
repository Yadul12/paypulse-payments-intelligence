"""Central configuration and path management for PayPulse."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DATA_DIR = ROOT_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
SQL_DIR = ROOT_DIR / "sql"
NOTEBOOKS_DIR = ROOT_DIR / "notebooks"
EXCEL_DIR = ROOT_DIR / "excel"
POWERBI_DIR = ROOT_DIR / "powerbi"
POWERBI_DATA_DIR = POWERBI_DIR / "data"
DOCS_DIR = ROOT_DIR / "docs"
SCREENSHOTS_DIR = DOCS_DIR / "screenshots"
DIAGRAMS_DIR = DOCS_DIR / "diagrams"

# Synthetic dataset parameters (explicitly synthetic)
RANDOM_SEED = 42
NUM_CUSTOMERS = 10_000
NUM_MERCHANTS = 1_000
TARGET_CLEAN_TRANSACTIONS = 150_000
DATE_START = "2025-12-01"
DATE_END = "2026-11-30"  # 12 full calendar months

# Database connection
PGHOST = os.getenv("PGHOST", "localhost")
PGPORT = int(os.getenv("PGPORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE", "paypulse")
PGUSER = os.getenv("PGUSER", "paypulse_user")
PGPASSWORD = os.getenv("PGPASSWORD", "paypulse_pass")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql+psycopg://{PGUSER}:{PGPASSWORD}@{PGHOST}:{PGPORT}/{PGDATABASE}",
)

DATASET_DISCLAIMER = (
    "SYNTHETIC DATASET NOTICE: All records in PayPulse are 100% synthetically "
    "generated for fintech analytics demonstration. Statistical anomaly flags "
    "indicate unusual patterns for analyst triage and do NOT represent confirmed fraud."
)

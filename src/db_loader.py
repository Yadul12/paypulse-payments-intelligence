"""
PayPulse PostgreSQL Schema Provisioning & High-Speed COPY Loader.

Applies sql/01_schema.sql and sql/02_views.sql, bulk loads all 7 cleaned tables
from data/processed/*.csv using PostgreSQL COPY, and runs ANALYZE + row-count
verification.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Dict

import psycopg

from src.config import (
    PGHOST,
    PGPORT,
    PGDATABASE,
    PGUSER,
    PGPASSWORD,
    PROCESSED_DATA_DIR,
    SQL_DIR,
)

LOAD_ORDER = [
    "payment_methods",
    "customers",
    "merchants",
    "transactions",
    "payment_attempts",
    "refunds",
    "transaction_status_history",
]


def get_connection() -> psycopg.Connection:
    return psycopg.connect(
        host=PGHOST,
        port=PGPORT,
        dbname=PGDATABASE,
        user=PGUSER,
        password=PGPASSWORD,
    )


def load_database() -> Dict[str, int]:
    t0 = time.perf_counter()
    schema_sql = (SQL_DIR / "01_schema.sql").read_text(encoding="utf-8")
    views_sql = (SQL_DIR / "02_views.sql").read_text(encoding="utf-8")

    print(f"[PayPulse DB] Connecting to PostgreSQL at {PGHOST}:{PGPORT}/{PGDATABASE}...")
    with get_connection() as conn:
        with conn.cursor() as cur:
            print("[PayPulse DB] Applying sql/01_schema.sql...")
            cur.execute(schema_sql)

            for table in LOAD_ORDER:
                csv_path: Path = PROCESSED_DATA_DIR / f"{table}.csv"
                if not csv_path.exists():
                    raise FileNotFoundError(f"Missing processed file: {csv_path}")
                t_start = time.perf_counter()
                copy_stmt = f"COPY {table} FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '')"
                with csv_path.open("r", encoding="utf-8") as fh:
                    with cur.copy(copy_stmt) as copy:
                        while chunk := fh.read(1024 * 1024):
                            copy.write(chunk)
                elapsed = time.perf_counter() - t_start
                print(f"  -> Loaded {table:<28} ({elapsed:.2f}s)")

            print("[PayPulse DB] Applying sql/02_views.sql...")
            cur.execute(views_sql)

            print("[PayPulse DB] Running ANALYZE on all tables...")
            for table in LOAD_ORDER:
                cur.execute(f"ANALYZE {table};")

        conn.commit()

        counts: Dict[str, int] = {}
        with conn.cursor() as cur:
            for table in LOAD_ORDER:
                cur.execute(f"SELECT COUNT(*) FROM {table};")
                counts[table] = int(cur.fetchone()[0])

            cur.execute("SELECT * FROM vw_executive_kpis;")
            kpi_cols = [desc[0] for desc in cur.description]
            kpi_row = cur.fetchone()
            print("\n[PayPulse DB] Executive KPI Snapshot (vw_executive_kpis):")
            for k, v in zip(kpi_cols, kpi_row):
                print(f"  {k:<32}: {v}")

    total_time = time.perf_counter() - t0
    print(f"\n[PayPulse DB] Load & verification complete in {total_time:.2f}s.")
    return counts


if __name__ == "__main__":
    load_database()

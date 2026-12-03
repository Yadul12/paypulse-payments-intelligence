"""
PayPulse SQL Query Suite Executor & Validator.

Parses `-- @query: ID | Title` blocks from sql/03_analytical_queries.sql and
sql/04_sql_interview_pack.sql, executes every query against live PostgreSQL,
records row counts and execution times, and exports a JSON verification report.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from src.config import SQL_DIR, PROCESSED_DATA_DIR
from src.db_loader import get_connection


QUERY_HEADER_RE = re.compile(r"^--\s*@query:\s*([A-Z0-9_]+)\s*\|\s*(.+)$")


def parse_named_queries(sql_file: Path) -> List[Tuple[str, str, str]]:
    """Return list of (query_id, title, sql_body) tuples from a structured SQL file."""
    lines = sql_file.read_text(encoding="utf-8").splitlines()
    queries: List[Tuple[str, str, str]] = []
    curr_id: str | None = None
    curr_title: str | None = None
    buf: List[str] = []

    for line in lines:
        m = QUERY_HEADER_RE.match(line.strip())
        if m:
            if curr_id is not None:
                body = "\n".join(buf).strip()
                if body:
                    queries.append((curr_id, curr_title or "", body))
            curr_id = m.group(1).strip()
            curr_title = m.group(2).strip()
            buf = []
        elif curr_id is not None:
            buf.append(line)

    if curr_id is not None:
        body = "\n".join(buf).strip()
        if body:
            queries.append((curr_id, curr_title or "", body))

    return queries


def execute_sql_file(sql_file: Path) -> List[Dict]:
    queries = parse_named_queries(sql_file)
    results: List[Dict] = []

    with get_connection() as conn:
        with conn.cursor() as cur:
            for qid, title, body in queries:
                t0 = time.perf_counter()
                cur.execute(body)
                rows = cur.fetchall()
                cols = [d[0] for d in cur.description] if cur.description else []
                elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
                sample = [
                    {c: (str(v) if v is not None else None) for c, v in zip(cols, r)}
                    for r in rows[:3]
                ]
                results.append(
                    {
                        "id": qid,
                        "title": title,
                        "row_count": len(rows),
                        "columns": cols,
                        "elapsed_ms": elapsed_ms,
                        "sample_rows": sample,
                    }
                )
    return results


def fetch_query_df(sql_text: str) -> pd.DataFrame:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_text)
            rows = cur.fetchall()
            cols = [d[0] for d in cur.description]
    return pd.DataFrame(rows, columns=cols)


def main() -> None:
    all_reports = {}
    for fname in ("03_analytical_queries.sql", "04_sql_interview_pack.sql"):
        path = SQL_DIR / fname
        print(f"[PayPulse SQL] Executing {fname}...")
        res = execute_sql_file(path)
        all_reports[fname] = res
        total_ms = sum(r["elapsed_ms"] for r in res)
        print(f"  -> {len(res)} queries executed cleanly in {total_ms:.1f} ms total!")
        for r in res:
            print(f"     {r['id']:<5} | {r['row_count']:>4} rows | {r['elapsed_ms']:>7.1f} ms | {r['title']}")

    out_path = PROCESSED_DATA_DIR / "sql_execution_report.json"
    out_path.write_text(json.dumps(all_reports, indent=2), encoding="utf-8")
    print(f"[PayPulse SQL] Full report saved to {out_path}")


if __name__ == "__main__":
    main()

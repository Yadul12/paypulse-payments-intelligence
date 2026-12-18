"""Static GitHub Pages build & aggregate JSON integrity verification for PayPulse."""

from __future__ import annotations

import json
import math
from pathlib import Path

from build_static_site import build_static_site
from src.analytics_engine import (
    build_enriched_transactions,
    compute_executive_kpis,
    detect_statistical_anomalies,
    load_processed_tables,
)
from src.config import DOCS_DIR


def test_paypulse_static_site_build_and_parity():
    build_static_site()

    assert (DOCS_DIR / "index.html").exists()
    assert (DOCS_DIR / ".nojekyll").exists()
    assert (DOCS_DIR / "assets" / "css" / "workbench.css").exists()
    assert (DOCS_DIR / "assets" / "js" / "workbench.js").exists()

    data_dir = DOCS_DIR / "data"
    for fname in ["metadata.json", "overview.json", "trends.json", "segments.json", "deep_dive.json", "insights.json"]:
        p = data_dir / fname
        assert p.exists(), f"Missing {fname}"
        raw = p.read_text(encoding="utf-8")
        assert "NaN" not in raw and "Infinity" not in raw
        assert '"full_name"' not in raw and '"email"' not in raw
        json.loads(raw)

    total_bytes = sum(f.stat().st_size for f in data_dir.glob("*.json"))
    assert total_bytes < 2_500_000, f"Static JSON payload too large: {total_bytes} bytes"

    tables = load_processed_tables(include_history=False)
    enriched = build_enriched_transactions(tables)
    canonical = compute_executive_kpis(enriched)
    anomalies = detect_statistical_anomalies(enriched)

    overview = json.loads((data_dir / "overview.json").read_text(encoding="utf-8"))
    kpis = overview["baseline_kpis"]
    assert int(kpis["total_transactions"]) == int(canonical["total_transactions"])
    assert math.isclose(kpis["total_transaction_value"], canonical["total_transaction_value"], abs_tol=0.05)
    assert math.isclose(kpis["successful_transaction_value"], canonical["successful_transaction_value"], abs_tol=0.05)
    assert math.isclose(kpis["success_rate_pct"], canonical["success_rate_pct"], abs_tol=0.01)

    cube = overview["cube"]
    assert sum(r["n"] for r in cube) == canonical["total_transactions"]
    assert math.isclose(sum(r["tv"] for r in cube), canonical["total_transaction_value"], abs_tol=1.0)

    dd = json.loads((data_dir / "deep_dive.json").read_text(encoding="utf-8"))
    assert len(dd["merchants_scorecard"]) == 1000
    assert len(dd["anomalies"]["velocity_customers"]) == min(100, len(anomalies["velocity_customers"]))

    meta = json.loads((data_dir / "metadata.json").read_text(encoding="utf-8"))
    for fig in meta["figures"]:
        assert (DOCS_DIR / "figures" / fig["filename"]).exists()

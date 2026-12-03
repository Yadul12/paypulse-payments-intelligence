"""
Generates high-resolution Architecture & ER diagram PNGs (docs/diagrams/)
and compiles docs/EXECUTIVE_INSIGHTS_REPORT.md directly from live warehouse metrics.
"""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

from src.analytics_engine import (
    build_enriched_transactions,
    compute_executive_kpis,
    detect_statistical_anomalies,
    load_processed_tables,
)
from src.config import DIAGRAMS_DIR, DOCS_DIR
from src.insights_generator import generate_evidence_based_insights


def draw_box(ax, x, y, w, h, title, body, fc="#EFF6FF", ec="#1D4ED8", title_bg="#1D4ED8", title_fc="#FFFFFF", fs_t=9.5, fs_b=7.8):
    # Outer container
    box = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.14",
        facecolor=fc, edgecolor=ec, linewidth=1.6, zorder=2
    )
    ax.add_patch(box)
    # Header bar
    hdr_h = min(0.42, h * 0.34)
    hdr = FancyBboxPatch(
        (x, y + h - hdr_h), w, hdr_h,
        boxstyle="round,pad=0.02,rounding_size=0.12",
        facecolor=title_bg, edgecolor=ec, linewidth=1.2, zorder=3
    )
    ax.add_patch(hdr)
    ax.text(x + w / 2, y + h - hdr_h / 2, title, ha="center", va="center",
            color=title_fc, fontsize=fs_t, fontweight="bold", zorder=4)
    ax.text(x + w / 2, y + (h - hdr_h) / 2, body, ha="center", va="center",
            color="#1E293B", fontsize=fs_b, linespacing=1.32, zorder=4)


def draw_arrow(ax, x1, y1, x2, y2, color="#475569"):
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="-|>,head_length=7,head_width=4.5",
        color=color, linewidth=1.7, zorder=5
    )
    ax.add_patch(arr)


def build_architecture_png() -> None:
    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(15, 8.2), dpi=200)
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 8.2)
    ax.axis("off")
    fig.patch.set_facecolor("#FFFFFF")

    # Title banner
    ax.text(7.5, 7.82, "PayPulse — Digital Payments & Transaction Intelligence Architecture",
            ha="center", va="center", fontsize=16, fontweight="bold", color="#0F172A")
    ax.text(7.5, 7.45, "End-to-End Synthetic Data Generation · ETL Data Quality · PostgreSQL 16 Warehouse · Multi-Surface BI & Anomaly Analytics",
            ha="center", va="center", fontsize=9.8, color="#475569")

    # Layer 1: Generation & Raw Landing
    draw_box(ax, 0.4, 5.2, 2.8, 1.8, "1. Synthetic Generator",
             "src/data_generator.py\n• 150k clean + defects\n• 10k customers, 1k merch\n• 12 months seasonality\n• Outage & anomaly cohorts",
             fc="#F8FAFC", ec="#334155", title_bg="#0F172A")

    draw_box(ax, 3.8, 5.2, 2.8, 1.8, "2. Raw Landing Zone",
             "data/raw/*.csv\n• 151,785 raw txns\n• Exact & Ref-ID dups\n• Missing fields / casing\n• Corrupt amounts & dates",
             fc="#FEF3C7", ec="#B45309", title_bg="#B45309")

    draw_box(ax, 7.2, 5.2, 3.1, 1.8, "3. ETL & Quality Engine",
             "src/etl_pipeline.py\n• Deduplication (TXN + Ref)\n• Contextual Imputation\n• FK & Timeline Validation\n• data_quality_audit.json",
             fc="#ECFDF5", ec="#0F766E", title_bg="#0F766E")

    draw_box(ax, 10.9, 5.2, 3.7, 1.8, "4. Canonical Processed Store",
             "data/processed/*.parquet + .csv\n• 7 clean normalized tables\n• 150,000 txns · 189k attempts\n• 5,423 refunds · 435k history\n• Single Source of Truth",
             fc="#EFF6FF", ec="#1D4ED8", title_bg="#1D4ED8")

    draw_arrow(ax, 3.22, 6.1, 3.78, 6.1)
    draw_arrow(ax, 6.62, 6.1, 7.18, 6.1)
    draw_arrow(ax, 10.32, 6.1, 10.88, 6.1)

    # Layer 2: Core Analytical Engines (PostgreSQL + Python Engine)
    draw_box(ax, 1.2, 2.75, 5.8, 1.85, "5A. PostgreSQL 16 Relational Warehouse (localhost:5432)",
             "sql/01_schema.sql (7 Tables · PK/FK/CHECK · 20 Indexes)  |  sql/02_views.sql\nsql/03_analytical_queries.sql (42 Production Queries)  |  sql/04_sql_interview_pack.sql (15 Queries)\nBulk COPY Loader (src/db_loader.py) · Verified SQL Execution Suite (src/sql_runner.py)",
             fc="#EEF2FF", ec="#3730A3", title_bg="#312E81", fs_b=8.0)

    draw_box(ax, 7.8, 2.75, 6.0, 1.85, "5B. Python Analytics & Interpretable Anomaly Engine",
             "src/analytics_engine.py & src/insights_generator.py\n• Exact KPI Parity vs PostgreSQL vw_executive_kpis (0.00% diff)\n• 6 Interpretable Anomaly Detectors (IQR, Z-Score, Rolling 14d, 3h Velocity, 1h Failures)\n• 14 Evidence-Based Insights · Composable Dashboard Filtering & CSV Export",
             fc="#F0FDF4", ec="#15803D", title_bg="#166534", fs_b=8.0)

    draw_arrow(ax, 12.2, 5.18, 5.5, 4.63, color="#1D4ED8")
    draw_arrow(ax, 12.75, 5.18, 11.2, 4.63, color="#15803D")

    # Layer 3: 5 Downstream Consumption & QA Products
    products = [
        (0.4, "Jupyter Notebook", "notebooks/\n• 14 EDA & ML sections\n• Chi2, Mann-Whitney, ADF\n• Executed charts & story", "#0284C7", "#F0F9FF"),
        (3.3, "10-Sheet Excel", "excel/PayPulse_*.xlsx\n• 30,718 live formulas\n• XLOOKUP, INDEX-MATCH\n• 0 errors in Excel 2024", "#15803D", "#F0FDF4"),
        (6.2, "Power BI Model", "powerbi/data/*.csv\n• 6 Star-Schema CSVs\n• 25+ DAX Measures\n• 5-Page BI Spec Guide", "#D97706", "#FFFBEB"),
        (9.1, "9-Page Streamlit", "streamlit_app.py\n• Interactive Plotly BI\n• Global Sidebar Filters\n• Live CSV Exports", "#DC2626", "#FEF2F2"),
        (12.0, "Pytest QA Suite", "tests/\n• SQL vs Python Parity\n• Excel Error Checks\n• Filter & Export Tests", "#6D28D9", "#F5F3FF"),
    ]
    for x0, t, b, ec, fc in products:
        draw_box(ax, x0, 0.45, 2.6, 1.7, t, b, fc=fc, ec=ec, title_bg=ec, fs_t=9.2, fs_b=7.6)

    draw_arrow(ax, 3.0, 2.73, 1.7, 2.18, color="#312E81")
    draw_arrow(ax, 4.2, 2.73, 4.6, 2.18, color="#312E81")
    draw_arrow(ax, 5.5, 2.73, 7.5, 2.18, color="#312E81")
    draw_arrow(ax, 10.6, 2.73, 10.4, 2.18, color="#15803D")
    draw_arrow(ax, 12.5, 2.73, 13.3, 2.18, color="#6D28D9")

    out = DIAGRAMS_DIR / "architecture.png"
    plt.tight_layout()
    plt.savefig(out, dpi=200, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    print(f"[PayPulse Diagrams] Wrote {out}")


def build_er_diagram_png() -> None:
    DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(15, 8.8), dpi=200)
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 8.8)
    ax.axis("off")
    fig.patch.set_facecolor("#FFFFFF")

    ax.text(7.5, 8.42, "PayPulse — 7-Table PostgreSQL Entity-Relationship Diagram",
            ha="center", va="center", fontsize=16, fontweight="bold", color="#0F172A")
    ax.text(7.5, 8.05, "Normalized OLTP/Analytics Relational Schema · Primary Keys (PK), Foreign Keys (FK), Unique & Domain Check Constraints",
            ha="center", va="center", fontsize=9.8, color="#475569")

    # Top row: 3 Dimension tables
    draw_box(
        ax, 0.4, 5.4, 4.1, 2.25, "customers (10,000 rows)",
        "PK  customer_id VARCHAR(16)\n     full_name VARCHAR(100)\nUQ  email VARCHAR(120)\n     region · customer_segment\n     kyc_tier · acquisition_channel\n     signup_date · is_active · risk_tier",
        fc="#F0F9FF", ec="#0284C7", title_bg="#0369A1", fs_b=7.9
    )
    draw_box(
        ax, 5.45, 5.4, 4.1, 2.25, "merchants (1,000 rows)",
        "PK  merchant_id VARCHAR(16)\n     merchant_name VARCHAR(120)\n     merchant_category · merchant_tier\n     region · onboarding_date\n     mdr_rate_pct · settlement_cycle_days\n     gateway_version · is_active",
        fc="#F0FDF4", ec="#15803D", title_bg="#166534", fs_b=7.9
    )
    draw_box(
        ax, 10.5, 5.4, 4.1, 2.25, "payment_methods (7 rows)",
        "PK  payment_method_id SMALLINT\nUQ  method_code VARCHAR(30)\nUQ  method_name VARCHAR(50)\n     rail_category VARCHAR(30)\n     processing_fee_pct · fixed_fee_usd\n     supports_instant · requires_3ds",
        fc="#FFFBEB", ec="#D97706", title_bg="#B45309", fs_b=7.9
    )

    # Center: Core transactions table
    draw_box(
        ax, 4.1, 2.65, 6.8, 2.25, "transactions (150,000 cleaned rows — Core Fact)",
        "PK  transaction_id VARCHAR(20)   |   UQ  transaction_reference_id VARCHAR(32)\n"
        "FK  customer_id -> customers  |  FK  merchant_id -> merchants  |  FK  payment_method_id -> payment_methods\n"
        "     transaction_timestamp · amount (>0) · currency ('USD') · status (SUCCESS/FAILED/REVERSED/PENDING)\n"
        "     failure_reason · channel · device_type · gateway_provider · processing_fee_usd · attempt_count · is_synthetic",
        fc="#EEF2FF", ec="#1D4ED8", title_bg="#1E3A8A", fs_t=10.2, fs_b=7.9
    )

    # Bottom row: 3 Child Fact / Audit tables
    draw_box(
        ax, 0.4, 0.35, 4.2, 1.85, "payment_attempts (189,102 rows)",
        "PK  attempt_id VARCHAR(24)\nFK  transaction_id -> transactions\nUQ  (transaction_id, attempt_number)\n     attempt_timestamp · gateway_provider\n     gateway_latency_ms · attempt_status · http_code",
        fc="#FEF2F2", ec="#DC2626", title_bg="#991B1B", fs_b=7.8
    )
    draw_box(
        ax, 5.4, 0.35, 4.2, 1.85, "refunds (5,423 rows)",
        "PK  refund_id VARCHAR(20)\nFK  transaction_id -> transactions\n     refund_amount (>0) · refund_type\n     refund_reason · refund_status\n     initiated_at · completed_at (>= init)",
        fc="#FAF5FF", ec="#7C3AED", title_bg="#5B21B6", fs_b=7.8
    )
    draw_box(
        ax, 10.4, 0.35, 4.2, 1.85, "transaction_status_history (435,238)",
        "PK  history_id BIGINT\nFK  transaction_id -> transactions\n     previous_status · new_status\n     changed_at TIMESTAMP\n     changed_by · notes",
        fc="#F8FAFC", ec="#475569", title_bg="#334155", fs_b=7.8
    )

    # Relationship arrows + cardinality labels
    draw_arrow(ax, 2.45, 5.38, 5.3, 4.92, color="#0369A1")
    ax.text(3.35, 5.20, "1 : N", fontsize=8.5, fontweight="bold", color="#0369A1")

    draw_arrow(ax, 7.5, 5.38, 7.5, 4.92, color="#166534")
    ax.text(7.72, 5.14, "1 : N", fontsize=8.5, fontweight="bold", color="#166534")

    draw_arrow(ax, 12.55, 5.38, 9.7, 4.92, color="#B45309")
    ax.text(11.35, 5.20, "1 : N", fontsize=8.5, fontweight="bold", color="#B45309")

    draw_arrow(ax, 5.5, 2.63, 2.6, 2.22, color="#991B1B")
    ax.text(3.6, 2.46, "1 : N (Retries)", fontsize=8.3, fontweight="bold", color="#991B1B")

    draw_arrow(ax, 7.5, 2.63, 7.5, 2.22, color="#5B21B6")
    ax.text(7.72, 2.40, "1 : 0..1", fontsize=8.3, fontweight="bold", color="#5B21B6")

    draw_arrow(ax, 9.5, 2.63, 12.3, 2.22, color="#334155")
    ax.text(11.15, 2.46, "1 : N (Audit)", fontsize=8.3, fontweight="bold", color="#334155")

    out = DIAGRAMS_DIR / "er_diagram.png"
    plt.tight_layout()
    plt.savefig(out, dpi=200, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    print(f"[PayPulse Diagrams] Wrote {out}")


def build_executive_insights_report() -> None:
    tables = load_processed_tables()
    df = build_enriched_transactions(tables)
    kpis = compute_executive_kpis(df)
    anomalies = detect_statistical_anomalies(df)
    insights = generate_evidence_based_insights(df, tables["payment_attempts"], anomalies)

    lines = [
        "# PayPulse – Executive Business Insights & Recommendations Report",
        "",
        "> **Synthetic Dataset & Analytical Governance Notice**: All figures in this report derive from the **100% synthetic** PayPulse digital payments dataset (`150,000` cleaned transactions across `10,000` customers and `1,000` merchants from `2025-12-01` to `2026-11-30`). Statistical relationships highlight observed associations and operational priorities; causal lift estimates require controlled A/B rollout verification. Statistical anomaly flags indicate unusual activity for triage and **never represent confirmed fraud**.",
        "",
        "---",
        "",
        "## Executive KPI Baseline (PostgreSQL & Python Verified)",
        "",
        "| KPI | Value | Analytical Context |",
        "|---|---:|---|",
        f"| **Total Attempted Transactions** | **{kpis['total_transactions']:,}** | Cleaned from 151,785 raw records (1,785 duplicates/defects resolved) |",
        f"| **Total Attempted TPV** | **${kpis['total_transaction_value']:,.2f}** | Gross payment demand across 7 rails and 5 channels |",
        f"| **Settled Transaction Value** | **${kpis['successful_transaction_value']:,.2f}** | {kpis['successful_transactions']:,} SUCCESS transactions |",
        f"| **Payment Success Rate** | **{kpis['success_rate_pct']:.2f}%** | Industry-benchmarked target uplift: +300 to +450 bps |",
        f"| **Payment Failure Rate** | **{kpis['failure_rate_pct']:.2f}%** | {kpis['failed_transactions']:,} FAILED txns (${kpis['failed_transaction_value']:,.2f} lost demand) |",
        f"| **Reversal Rate** | **{kpis['reversal_rate_pct']:.2f}%** | {kpis['reversed_transactions']:,} REVERSED txns (${kpis['reversed_transaction_value']:,.2f}) |",
        f"| **Processed Refund Rate** | **{kpis['refund_rate_pct']:.2f}%** | {kpis['processed_refund_count']:,} refunds (${kpis['total_refund_value']:,.2f}; {kpis['refund_value_rate_pct']:.2f}% of settled TPV) |",
        f"| **Average / Median Ticket** | **${kpis['average_transaction_value']:,.2f} / ${kpis['median_transaction_value']:,.2f}** | Right-skewed log-normal distribution across 10 verticals |",
        f"| **Estimated Unrealized Gross MDR** | **${kpis['estimated_lost_mdr_usd']:,.2f}** | Fee revenue associated with failed & reversed volume |",
        "",
        "---",
        "",
        "## 14 Evidence-Based Business Insights & Action Plans",
        "",
    ]

    for ins in insights:
        lines.extend(
            [
                f"### {ins['id']}: {ins['title']} (`{ins['priority']}` · `{ins['domain']}`)",
                "",
                f"- **Metric:** {ins['metric']}",
                f"- **Supporting Analysis:** {ins['supporting_analysis']}",
                f"- **Business Interpretation:** {ins['business_interpretation']}",
                f"- **Potential Operational Issue:** {ins['operational_issue']}",
                f"- **Recommended Action:** {ins['recommended_action']}",
                f"- **KPI to Monitor:** {ins['monitoring_kpi']}",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "",
            "## Prioritized 90-Day Payment Success Improvement Roadmap",
            "",
            "| Horizon | Initiative | Primary Target Insights | Expected Operational Focus |",
            "|---|---|---|---|",
            "| **Days 1–30 (Quick Wins)** | Automated multi-gateway circuit breakers (ApexGate failover), reschedule recurring billing out of 01–03h maintenance window, deploy velocity cooldowns on rapid 1h failure streaks | INS-03, INS-04, INS-07, INS-13 | Immediate reduction in technical timeout spikes and rapid retry storms |",
            "| **Days 31–60 (Core Uplift)** | Enterprise & Mid-Market `v1.9 Legacy` → `v3.2 Modern` SDK migration sprint; decline-code-aware silent retry orchestration; 1-click fallback from Net Banking to Instant Rail / Digital Wallet | INS-01, INS-02, INS-06, INS-10 | Recoverable TPV lift across highest-failure rails and legacy accounts |",
            "| **Days 61–90 (Strategic Yield)** | 3DS2 frictionless TRA exemptions for `$1,000+` & SMB/Premium tickets; vertical-aware Fashion/Travel refund wallet-credit program; instant-rail refund disbursement SLA (<48h) | INS-08, INS-09, INS-11, INS-12, INS-14 | Higher net retained TPV, lower non-refundable scheme fees, and Q4 resilience |",
            "",
        ]
    )

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    out = DOCS_DIR / "EXECUTIVE_INSIGHTS_REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"[PayPulse Docs] Wrote {out} ({len(insights)} insights)")


if __name__ == "__main__":
    build_architecture_png()
    build_er_diagram_png()
    build_executive_insights_report()

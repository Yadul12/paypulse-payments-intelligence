"""
PayPulse Advanced 10-Sheet Excel Workbook Generator.

Generates excel/PayPulse_Payments_Intelligence.xlsx with 10 structured worksheets:
  1. Raw_Transactions
  2. Cleaned_Transactions
  3. Customer_Analysis
  4. Merchant_Analysis
  5. Payment_Status
  6. Refund_Analysis
  7. Monthly_Summary
  8. Pivot_Analysis
  9. Payment_Dashboard
 10. Formula_Guide

Demonstrates live Excel formulas: XLOOKUP, INDEX-MATCH, SUMIFS, COUNTIFS,
AVERAGEIFS, IF, IFS, IFERROR, SUMPRODUCT, RANK.EQ, TEXT, Date/Time functions,
conditional formatting, data validation dropdowns, and embedded charts.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import openpyxl
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from src.analytics_engine import (
    build_enriched_transactions,
    compute_executive_kpis,
    load_processed_tables,
)
from src.config import EXCEL_DIR, RANDOM_SEED


# --- Palette & Reusable Styles (Fintech Navy / Slate / Emerald / Coral) ---
NAVY_DARK = "0F172A"
NAVY_MID = "1E3A5F"
SLATE_HDR = "334155"
ACCENT_BLUE = "2563EB"
LIGHT_BG = "F8FAFC"
ZEBRA_BG = "F1F5F9"
CARD_BG = "EFF6FF"
BORDER_CLR = "CBD5E1"
GREEN_BG = "DCFCE7"
GREEN_TXT = "166534"
RED_BG = "FEE2E2"
RED_TXT = "991B1B"
AMBER_BG = "FEF3C7"
AMBER_TXT = "92400E"

THIN_SIDE = Side(style="thin", color=BORDER_CLR)
MED_NAVY = Side(style="medium", color=NAVY_MID)
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
CARD_BORDER = Border(left=MED_NAVY, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)

FONT_TITLE = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
FONT_SUBTITLE = Font(name="Calibri", size=10, italic=True, color="E2E8F0")
FONT_SEC_HDR = Font(name="Calibri", size=12, bold=True, color=NAVY_DARK)
FONT_TBL_HDR = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
FONT_BODY = Font(name="Calibri", size=10, color="1E293B")
FONT_BOLD = Font(name="Calibri", size=10, bold=True, color=NAVY_DARK)
FONT_KPI_LBL = Font(name="Calibri", size=9, bold=True, color="475569")
FONT_KPI_VAL = Font(name="Calibri", size=15, bold=True, color=NAVY_DARK)

FILL_NAVY = PatternFill("solid", fgColor=NAVY_DARK)
FILL_HDR = PatternFill("solid", fgColor=NAVY_MID)
FILL_SUBHDR = PatternFill("solid", fgColor=SLATE_HDR)
FILL_ZEBRA = PatternFill("solid", fgColor=ZEBRA_BG)
FILL_CARD = PatternFill("solid", fgColor=CARD_BG)
FILL_AMBER = PatternFill("solid", fgColor=AMBER_BG)
FILL_GREEN = PatternFill("solid", fgColor=GREEN_BG)
FILL_RED = PatternFill("solid", fgColor=RED_BG)


def style_banner(ws, max_col: int, title: str, subtitle: str) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    c1 = ws.cell(1, 1, title)
    c2 = ws.cell(2, 1, subtitle)
    c1.font = FONT_TITLE
    c2.font = FONT_SUBTITLE
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    for col in range(1, max_col + 1):
        ws.cell(1, col).fill = FILL_NAVY
        ws.cell(2, col).fill = FILL_NAVY
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 19


def style_table_header(ws, row: int, start_col: int, headers: list[str]) -> None:
    ws.row_dimensions[row].height = 24
    for offset, h in enumerate(headers):
        cell = ws.cell(row, start_col + offset, h)
        cell.font = FONT_TBL_HDR
        cell.fill = FILL_HDR
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = CELL_BORDER


def auto_fit_columns(ws, min_w: int = 11, max_w: int = 34) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            if cell.row <= 2:
                continue
            val = cell.value
            if val is None:
                continue
            s = str(val)
            if s.startswith("="):
                max_len = max(max_len, 14)
            else:
                max_len = max(max_len, len(s))
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, min_w), max_w)


def prepare_excel_sample(tables: dict[str, pd.DataFrame], enriched: pd.DataFrame) -> dict:
    """
    Build a cohesive, referentially intact analytical sample (~2,600 cleaned txns
    across 150 merchants and 250 customers, plus 110 raw dirty/duplicate rows)
    so every XLOOKUP / INDEX-MATCH / SUMIFS / COUNTIFS resolves 100% dynamically
    with fast Excel recalculation (<2s).
    """
    rng = np.random.default_rng(RANDOM_SEED)

    # Pick top 150 merchants by volume (ensuring all 10 categories represented)
    top_merch_ids = (
        enriched.groupby("merchant_id")["amount"]
        .sum()
        .sort_values(ascending=False)
        .head(150)
        .index.tolist()
    )
    sub_m = enriched[enriched["merchant_id"].isin(top_merch_ids)]

    # Pick top 250 customers active within those merchants
    top_cust_ids = (
        sub_m.groupby("customer_id")["transaction_id"]
        .count()
        .sort_values(ascending=False)
        .head(250)
        .index.tolist()
    )
    pool = sub_m[sub_m["customer_id"].isin(top_cust_ids)].copy()

    # Sample up to 2,500 transactions stratified across months so all 12 months are rich
    target_n = min(2500, len(pool))
    clean_sample = pool.sample(n=target_n, random_state=RANDOM_SEED).sort_values("transaction_timestamp").reset_index(drop=True)

    # Ensure every selected customer & merchant appears
    customers_sample = (
        tables["customers"][tables["customers"]["customer_id"].isin(clean_sample["customer_id"].unique())]
        .sort_values("customer_id")
        .reset_index(drop=True)
    )
    merchants_sample = (
        tables["merchants"][tables["merchants"]["merchant_id"].isin(clean_sample["merchant_id"].unique())]
        .sort_values("merchant_id")
        .reset_index(drop=True)
    )
    refunds_sample = (
        tables["refunds"][tables["refunds"]["transaction_id"].isin(clean_sample["transaction_id"].unique())]
        .sort_values("refund_id")
        .reset_index(drop=True)
    )
    # If refunds in sample are small (<120), pull extra refunded txns from pool so Refund_Analysis is rich
    if len(refunds_sample) < 140:
        extra_ref_tx = pool[(pool["refund_status"].notna()) & (~pool["transaction_id"].isin(clean_sample["transaction_id"]))].head(100)
        if len(extra_ref_tx) > 0:
            clean_sample = pd.concat([clean_sample, extra_ref_tx], ignore_index=True).sort_values("transaction_timestamp").reset_index(drop=True)
            customers_sample = (
                tables["customers"][tables["customers"]["customer_id"].isin(clean_sample["customer_id"].unique())]
                .sort_values("customer_id")
                .reset_index(drop=True)
            )
            merchants_sample = (
                tables["merchants"][tables["merchants"]["merchant_id"].isin(clean_sample["merchant_id"].unique())]
                .sort_values("merchant_id")
                .reset_index(drop=True)
            )
            refunds_sample = (
                tables["refunds"][tables["refunds"]["transaction_id"].isin(clean_sample["transaction_id"].unique())]
                .sort_values("refund_id")
                .reset_index(drop=True)
            )

    # Build Raw_Transactions with realistic injected dirty strings, nulls, and 80 exact/near duplicates
    raw_cols = [
        "transaction_id", "transaction_reference_id", "customer_id", "merchant_id",
        "payment_method_id", "transaction_timestamp", "amount", "status",
        "failure_reason", "channel", "gateway_provider", "processing_fee_usd", "attempt_count",
    ]
    raw_sample = clean_sample[raw_cols].copy()
    # Inject visible dirty casing/whitespace on 60 rows and nulls on 25 rows
    dirty_idx = rng.choice(len(raw_sample), size=60, replace=False)
    raw_sample.loc[dirty_idx[:30], "status"] = " " + raw_sample.loc[dirty_idx[:30], "status"].str.lower() + " "
    raw_sample.loc[dirty_idx[30:], "channel"] = raw_sample.loc[dirty_idx[30:], "channel"].str.lower() + " "
    dups = raw_sample.sample(n=75, random_state=RANDOM_SEED + 5).copy()
    bad_amt = raw_sample.sample(n=15, random_state=RANDOM_SEED + 9).copy()
    bad_amt["transaction_id"] = [f"TXN-BAD{i:04d}" for i in range(1, 16)]
    bad_amt["amount"] = -25.00
    raw_sample = pd.concat([raw_sample, dups, bad_amt], ignore_index=True)

    return {
        "raw_tx": raw_sample,
        "clean_tx": clean_sample,
        "customers": customers_sample,
        "merchants": merchants_sample,
        "payment_methods": tables["payment_methods"].sort_values("payment_method_id").reset_index(drop=True),
        "refunds": refunds_sample,
        "full_kpis": compute_executive_kpis(enriched),
    }


def build_workbook() -> None:
    print("[PayPulse Excel] Loading processed tables...")
    tables = load_processed_tables()
    enriched = build_enriched_transactions(tables)
    sample = prepare_excel_sample(tables, enriched)

    wb = openpyxl.Workbook()
    # Remove default sheet and create the exact 10 required worksheets in logical presentation order
    wb.remove(wb.active)
    sheet_names = [
        "Payment_Dashboard",
        "Raw_Transactions",
        "Cleaned_Transactions",
        "Customer_Analysis",
        "Merchant_Analysis",
        "Payment_Status",
        "Refund_Analysis",
        "Monthly_Summary",
        "Pivot_Analysis",
        "Formula_Guide",
    ]
    sheets = {name: wb.create_sheet(title=name) for name in sheet_names}

    # Exact row spans for live formulas
    n_raw = len(sample["raw_tx"])
    n_clean = len(sample["clean_tx"])
    n_cust = len(sample["customers"])
    n_merch = len(sample["merchants"])
    n_pm = len(sample["payment_methods"])
    n_ref = len(sample["refunds"])

    clean_start, clean_end = 5, 4 + n_clean
    cust_start, cust_end = 5, 4 + n_cust
    merch_start, merch_end = 5, 4 + n_merch
    pm_start, pm_end = 5, 4 + n_pm
    ref_start, ref_end = 5, 4 + n_ref

    # =========================================================================
    # 1. Raw_Transactions
    # =========================================================================
    ws_raw = sheets["Raw_Transactions"]
    ws_raw.views.sheetView[0].showGridLines = True
    style_banner(
        ws_raw,
        15,
        "PayPulse — Raw Synthetic Transactions Landing Extract",
        f"SYNTHETIC DATASET SAMPLE ({n_raw:,} raw rows incl. injected duplicates, whitespace/casing issues & negative-amount defects prior to cleaning)",
    )
    raw_headers = [
        "transaction_id", "transaction_reference_id", "customer_id", "merchant_id",
        "payment_method_id", "transaction_timestamp", "amount", "status",
        "failure_reason", "channel", "gateway_provider", "processing_fee_usd",
        "attempt_count", "Dup_Check_Flag", "DQ_Issue_Status",
    ]
    style_table_header(ws_raw, 4, 1, raw_headers)
    raw_df = sample["raw_tx"]
    for idx, row in enumerate(raw_df.itertuples(index=False), start=5):
        ws_raw.cell(idx, 1, row.transaction_id)
        ws_raw.cell(idx, 2, row.transaction_reference_id)
        ws_raw.cell(idx, 3, row.customer_id)
        ws_raw.cell(idx, 4, row.merchant_id)
        ws_raw.cell(idx, 5, int(row.payment_method_id))
        ws_raw.cell(idx, 6, pd.Timestamp(row.transaction_timestamp).to_pydatetime())
        ws_raw.cell(idx, 6).number_format = "yyyy-mm-dd hh:mm:ss"
        ws_raw.cell(idx, 7, float(row.amount)).number_format = "$#,##0.00"
        ws_raw.cell(idx, 8, row.status)
        ws_raw.cell(idx, 9, row.failure_reason if pd.notna(row.failure_reason) else "")
        ws_raw.cell(idx, 10, row.channel if pd.notna(row.channel) else "")
        ws_raw.cell(idx, 11, row.gateway_provider)
        ws_raw.cell(idx, 12, float(row.processing_fee_usd)).number_format = "$#,##0.00"
        ws_raw.cell(idx, 13, int(row.attempt_count))
        # Live COUNTIF duplicate check + IFS data quality flag
        ws_raw.cell(idx, 14, f'=IF(COUNTIF($B$5:$B${4+n_raw},B{idx})>1,"DUPLICATE","UNIQUE")')
        ws_raw.cell(
            idx,
            15,
            f'=_xlfn.IFS(G{idx}<=0,"INVALID_AMOUNT",N{idx}="DUPLICATE","DUPLICATE_REF",H{idx}<>UPPER(TRIM(H{idx})),"DIRTY_CASING",TRUE,"VALID")',
        )
    ws_raw.freeze_panes = "A5"
    ws_raw.auto_filter.ref = f"A4:O{4+n_raw}"
    ws_raw.conditional_formatting.add(
        f"O5:O{4+n_raw}",
        CellIsRule(operator="notEqual", formula=['"VALID"'], fill=FILL_RED, font=Font(color=RED_TXT, bold=True)),
    )

    # =========================================================================
    # 2. Cleaned_Transactions (with XLOOKUP, INDEX-MATCH, TEXT, Date, IFS, IFERROR)
    # =========================================================================
    ws_cln = sheets["Cleaned_Transactions"]
    style_banner(
        ws_cln,
        21,
        "PayPulse — Cleaned & Enriched Transactions Fact Sheet (Formula-Driven)",
        f"SYNTHETIC DATASET ({n_clean:,} deduplicated rows) | Enriched dynamically via XLOOKUP, INDEX-MATCH, TEXT, Date/Time & Statistical Anomaly Flagging",
    )
    cln_headers = [
        "transaction_id", "transaction_reference_id", "customer_id", "merchant_id",
        "payment_method_id", "transaction_timestamp", "amount", "status",
        "failure_reason", "channel", "gateway_provider", "processing_fee_usd",
        "attempt_count", "Year_Month", "Txn_Hour", "Day_of_Week",
        "Payment_Method_Name", "Merchant_Category", "Customer_Segment",
        "Ticket_Bracket", "High_Value_Anomaly_Flag",
    ]
    style_table_header(ws_cln, 4, 1, cln_headers)
    cln_df = sample["clean_tx"]
    for idx, row in enumerate(cln_df.itertuples(index=False), start=clean_start):
        ws_cln.cell(idx, 1, row.transaction_id)
        ws_cln.cell(idx, 2, row.transaction_reference_id)
        ws_cln.cell(idx, 3, row.customer_id)
        ws_cln.cell(idx, 4, row.merchant_id)
        ws_cln.cell(idx, 5, int(row.payment_method_id))
        ws_cln.cell(idx, 6, pd.Timestamp(row.transaction_timestamp).to_pydatetime())
        ws_cln.cell(idx, 6).number_format = "yyyy-mm-dd hh:mm:ss"
        ws_cln.cell(idx, 7, float(row.amount)).number_format = "$#,##0.00"
        ws_cln.cell(idx, 8, str(row.status).strip().upper())
        ws_cln.cell(idx, 9, row.failure_reason if pd.notna(row.failure_reason) else "")
        ws_cln.cell(idx, 10, str(row.channel).strip())
        ws_cln.cell(idx, 11, row.gateway_provider)
        ws_cln.cell(idx, 12, float(row.processing_fee_usd)).number_format = "$#,##0.00"
        ws_cln.cell(idx, 13, int(row.attempt_count))
        # Formula-driven temporal & dimension enrichment columns
        ws_cln.cell(idx, 14, f'=TEXT(F{idx},"yyyy-mm")')
        ws_cln.cell(idx, 15, f"=HOUR(F{idx})")
        ws_cln.cell(idx, 16, f'=TEXT(F{idx},"ddd")')
        ws_cln.cell(
            idx,
            17,
            f'=IFERROR(_xlfn.XLOOKUP(E{idx},Payment_Status!$A${pm_start}:$A${pm_end},Payment_Status!$B${pm_start}:$B${pm_end},"Unknown"),"Unknown")',
        )
        ws_cln.cell(
            idx,
            18,
            f'=IFERROR(_xlfn.XLOOKUP(D{idx},Merchant_Analysis!$A${merch_start}:$A${merch_end},Merchant_Analysis!$C${merch_start}:$C${merch_end},"Other"),"Other")',
        )
        ws_cln.cell(
            idx,
            19,
            f'=IFERROR(INDEX(Customer_Analysis!$C${cust_start}:$C${cust_end},MATCH(C{idx},Customer_Analysis!$A${cust_start}:$A${cust_end},0)),"Other")',
        )
        ws_cln.cell(
            idx,
            20,
            f'=_xlfn.IFS(G{idx}<25,"Micro (<$25)",G{idx}<75,"Small ($25-$75)",G{idx}<200,"Medium ($75-$200)",G{idx}<500,"High ($200-$500)",TRUE,"Enterprise ($500+)")',
        )
        # Statistical anomaly flag (global IQR extreme upper fence = Q3 + 3*IQR; NOT confirmed fraud!)
        ws_cln.cell(
            idx,
            21,
            f'=IF(G{idx}>(QUARTILE($G${clean_start}:$G${clean_end},3)+3*(QUARTILE($G${clean_start}:$G${clean_end},3)-QUARTILE($G${clean_start}:$G${clean_end},1))),"UNUSUAL_HIGH_VALUE","NORMAL")',
        )
    ws_cln.freeze_panes = "A5"
    ws_cln.auto_filter.ref = f"A4:U{clean_end}"
    ws_cln.conditional_formatting.add(
        f"U{clean_start}:U{clean_end}",
        CellIsRule(operator="equal", formula=['"UNUSUAL_HIGH_VALUE"'], fill=FILL_AMBER, font=Font(color=AMBER_TXT, bold=True)),
    )

    # =========================================================================
    # 3. Customer_Analysis (COUNTIFS, SUMIFS, AVERAGEIFS, RANK.EQ, IFS)
    # =========================================================================
    ws_cust = sheets["Customer_Analysis"]
    style_banner(
        ws_cust,
        13,
        "PayPulse — Customer Transaction Behaviour & Value Analysis",
        "Live COUNTIFS / SUMIFS / AVERAGEIFS / RANK.EQ / IFS analytics per customer | Anomaly flags indicate statistical velocity, NOT confirmed fraud",
    )
    cust_headers = [
        "Customer_ID", "Full_Name", "Customer_Segment", "Region", "KYC_Tier",
        "Total_Txns", "Successful_Txns", "Failed_Txns", "Total_Spend_USD",
        "Avg_Ticket_USD", "Success_Rate_Pct", "Spend_Rank", "Activity_Tier",
    ]
    style_table_header(ws_cust, 4, 1, cust_headers)
    for idx, row in enumerate(sample["customers"].itertuples(index=False), start=cust_start):
        ws_cust.cell(idx, 1, row.customer_id)
        ws_cust.cell(idx, 2, row.full_name)
        ws_cust.cell(idx, 3, row.customer_segment)
        ws_cust.cell(idx, 4, row.region)
        ws_cust.cell(idx, 5, row.kyc_tier)
        ws_cust.cell(idx, 6, f'=COUNTIF(Cleaned_Transactions!$C${clean_start}:$C${clean_end},A{idx})').number_format = "#,##0"
        ws_cust.cell(idx, 7, f'=COUNTIFS(Cleaned_Transactions!$C${clean_start}:$C${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "#,##0"
        ws_cust.cell(idx, 8, f'=COUNTIFS(Cleaned_Transactions!$C${clean_start}:$C${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED")').number_format = "#,##0"
        ws_cust.cell(idx, 9, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$C${clean_start}:$C${clean_end},A{idx})').number_format = "$#,##0.00"
        ws_cust.cell(idx, 10, f'=IFERROR(AVERAGEIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$C${clean_start}:$C${clean_end},A{idx}),0)').number_format = "$#,##0.00"
        ws_cust.cell(idx, 11, f"=IFERROR(G{idx}/F{idx},0)").number_format = "0.0%"
        ws_cust.cell(idx, 12, f"=_xlfn.RANK.EQ(I{idx},$I${cust_start}:$I${cust_end},0)").number_format = "#,##0"
        ws_cust.cell(
            idx,
            13,
            f'=_xlfn.IFS(I{idx}>=3000,"VIP High-Value",F{idx}>=12,"Power Repeat",F{idx}>=5,"Active Regular",F{idx}>=2,"Repeat",TRUE,"Single Txn")',
        )
    # Totals row
    tot_c = cust_end + 1
    ws_cust.cell(tot_c, 1, "TOTAL / AVG").font = FONT_BOLD
    ws_cust.cell(tot_c, 6, f"=SUM(F{cust_start}:F{cust_end})").number_format = "#,##0"
    ws_cust.cell(tot_c, 7, f"=SUM(G{cust_start}:G{cust_end})").number_format = "#,##0"
    ws_cust.cell(tot_c, 8, f"=SUM(H{cust_start}:H{cust_end})").number_format = "#,##0"
    ws_cust.cell(tot_c, 9, f"=SUM(I{cust_start}:I{cust_end})").number_format = "$#,##0.00"
    ws_cust.cell(tot_c, 10, f"=IFERROR(I{tot_c}/F{tot_c},0)").number_format = "$#,##0.00"
    ws_cust.cell(tot_c, 11, f"=IFERROR(G{tot_c}/F{tot_c},0)").number_format = "0.0%"
    for col in range(1, 14):
        ws_cust.cell(tot_c, col).font = FONT_BOLD
        ws_cust.cell(tot_c, col).fill = FILL_ZEBRA
    ws_cust.freeze_panes = "A5"
    ws_cust.conditional_formatting.add(
        f"I{cust_start}:I{cust_end}", DataBarRule(start_type="min", end_type="max", color="2563EB")
    )

    # =========================================================================
    # 4. Merchant_Analysis (SUMIFS, COUNTIFS, AVERAGEIFS, RANK.EQ, SUMPRODUCT)
    # =========================================================================
    ws_merch = sheets["Merchant_Analysis"]
    style_banner(
        ws_merch,
        15,
        "PayPulse — Merchant Performance, Reliability & Value Concentration",
        "Dynamic merchant scorecard with MDR fee economics (SUMPRODUCT), Pareto value contribution, and failure-rate risk alerts",
    )
    merch_headers = [
        "Merchant_ID", "Merchant_Name", "Merchant_Category", "Merchant_Tier",
        "Gateway_Version", "MDR_Rate_Pct", "Total_Txns", "Successful_Txns",
        "Failed_Txns", "Total_Value_USD", "Settled_Value_USD", "Avg_Ticket_USD",
        "Failure_Rate_Pct", "Value_Share_Pct", "TPV_Rank",
    ]
    style_table_header(ws_merch, 4, 1, merch_headers)
    for idx, row in enumerate(sample["merchants"].itertuples(index=False), start=merch_start):
        ws_merch.cell(idx, 1, row.merchant_id)
        ws_merch.cell(idx, 2, row.merchant_name)
        ws_merch.cell(idx, 3, row.merchant_category)
        ws_merch.cell(idx, 4, row.merchant_tier)
        ws_merch.cell(idx, 5, row.gateway_version)
        ws_merch.cell(idx, 6, float(row.mdr_rate_pct) / 100.0).number_format = "0.00%"
        ws_merch.cell(idx, 7, f'=COUNTIF(Cleaned_Transactions!$D${clean_start}:$D${clean_end},A{idx})').number_format = "#,##0"
        ws_merch.cell(idx, 8, f'=COUNTIFS(Cleaned_Transactions!$D${clean_start}:$D${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "#,##0"
        ws_merch.cell(idx, 9, f'=COUNTIFS(Cleaned_Transactions!$D${clean_start}:$D${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED")').number_format = "#,##0"
        ws_merch.cell(idx, 10, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$D${clean_start}:$D${clean_end},A{idx})').number_format = "$#,##0.00"
        ws_merch.cell(idx, 11, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$D${clean_start}:$D${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "$#,##0.00"
        ws_merch.cell(idx, 12, f'=IFERROR(AVERAGEIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$D${clean_start}:$D${clean_end},A{idx}),0)').number_format = "$#,##0.00"
        ws_merch.cell(idx, 13, f"=IFERROR(I{idx}/G{idx},0)").number_format = "0.0%"
        ws_merch.cell(idx, 14, f"=IFERROR(J{idx}/SUM($J${merch_start}:$J${merch_end}),0)").number_format = "0.00%"
        ws_merch.cell(idx, 15, f"=_xlfn.RANK.EQ(J{idx},$J${merch_start}:$J${merch_end},0)").number_format = "#,##0"
    tot_m = merch_end + 1
    ws_merch.cell(tot_m, 1, "TOTAL / WEIGHTED")
    ws_merch.cell(tot_m, 6, f"=IFERROR(SUMPRODUCT(F{merch_start}:F{merch_end},K{merch_start}:K{merch_end})/SUM(K{merch_start}:K{merch_end}),0)").number_format = "0.00%"
    ws_merch.cell(tot_m, 7, f"=SUM(G{merch_start}:G{merch_end})").number_format = "#,##0"
    ws_merch.cell(tot_m, 8, f"=SUM(H{merch_start}:H{merch_end})").number_format = "#,##0"
    ws_merch.cell(tot_m, 9, f"=SUM(I{merch_start}:I{merch_end})").number_format = "#,##0"
    ws_merch.cell(tot_m, 10, f"=SUM(J{merch_start}:J{merch_end})").number_format = "$#,##0.00"
    ws_merch.cell(tot_m, 11, f"=SUM(K{merch_start}:K{merch_end})").number_format = "$#,##0.00"
    ws_merch.cell(tot_m, 12, f"=IFERROR(J{tot_m}/G{tot_m},0)").number_format = "$#,##0.00"
    ws_merch.cell(tot_m, 13, f"=IFERROR(I{tot_m}/G{tot_m},0)").number_format = "0.0%"
    ws_merch.cell(tot_m, 14, f"=SUM(N{merch_start}:N{merch_end})").number_format = "0.0%"
    for col in range(1, 16):
        ws_merch.cell(tot_m, col).font = FONT_BOLD
        ws_merch.cell(tot_m, col).fill = FILL_ZEBRA
    # Estimated Gross MDR Revenue using SUMPRODUCT
    ws_merch.cell(tot_m + 2, 1, "Estimated Settled Gross MDR Revenue (SUMPRODUCT):").font = FONT_BOLD
    ws_merch.cell(tot_m + 2, 5, f"=SUMPRODUCT(F{merch_start}:F{merch_end},K{merch_start}:K{merch_end})").number_format = "$#,##0.00"
    ws_merch.cell(tot_m + 2, 5).font = FONT_KPI_VAL
    ws_merch.freeze_panes = "A5"
    ws_merch.conditional_formatting.add(
        f"M{merch_start}:M{merch_end}",
        CellIsRule(operator="greaterThan", formula=["0.18"], fill=FILL_RED, font=Font(color=RED_TXT, bold=True)),
    )

    # =========================================================================
    # 5. Payment_Status (Payment Methods Lookup + Status + Failure Reasons)
    # =========================================================================
    ws_ps = sheets["Payment_Status"]
    style_banner(
        ws_ps,
        12,
        "PayPulse — Payment Method Reliability, Status Mix & Failure Reasons",
        "Payment Method lookup dimension + live COUNTIFS / SUMIFS success, failure & reversal breakdown",
    )
    pm_headers = [
        "Method_ID", "Payment_Method", "Rail_Category", "Fee_Pct",
        "Total_Txns", "Success_Txns", "Failed_Txns", "Reversed_Txns",
        "Total_Value_USD", "Failed_Value_USD", "Success_Rate", "Failure_Rate",
    ]
    style_table_header(ws_ps, 4, 1, pm_headers)
    for idx, row in enumerate(sample["payment_methods"].itertuples(index=False), start=pm_start):
        ws_ps.cell(idx, 1, int(row.payment_method_id))
        ws_ps.cell(idx, 2, row.method_name)
        ws_ps.cell(idx, 3, row.rail_category)
        ws_ps.cell(idx, 4, float(row.processing_fee_pct) / 100.0).number_format = "0.00%"
        ws_ps.cell(idx, 5, f"=COUNTIF(Cleaned_Transactions!$E${clean_start}:$E${clean_end},A{idx})").number_format = "#,##0"
        ws_ps.cell(idx, 6, f'=COUNTIFS(Cleaned_Transactions!$E${clean_start}:$E${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "#,##0"
        ws_ps.cell(idx, 7, f'=COUNTIFS(Cleaned_Transactions!$E${clean_start}:$E${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED")').number_format = "#,##0"
        ws_ps.cell(idx, 8, f'=COUNTIFS(Cleaned_Transactions!$E${clean_start}:$E${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"REVERSED")').number_format = "#,##0"
        ws_ps.cell(idx, 9, f"=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$E${clean_start}:$E${clean_end},A{idx})").number_format = "$#,##0.00"
        ws_ps.cell(idx, 10, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$E${clean_start}:$E${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED")').number_format = "$#,##0.00"
        ws_ps.cell(idx, 11, f"=IFERROR(F{idx}/E{idx},0)").number_format = "0.0%"
        ws_ps.cell(idx, 12, f"=IFERROR(G{idx}/E{idx},0)").number_format = "0.0%"
    pm_tot = pm_end + 1
    ws_ps.cell(pm_tot, 2, "ALL PAYMENT METHODS")
    for c in (5, 6, 7, 8):
        ws_ps.cell(pm_tot, c, f"=SUM({get_column_letter(c)}{pm_start}:{get_column_letter(c)}{pm_end})").number_format = "#,##0"
    for c in (9, 10):
        ws_ps.cell(pm_tot, c, f"=SUM({get_column_letter(c)}{pm_start}:{get_column_letter(c)}{pm_end})").number_format = "$#,##0.00"
    ws_ps.cell(pm_tot, 11, f"=IFERROR(F{pm_tot}/E{pm_tot},0)").number_format = "0.0%"
    ws_ps.cell(pm_tot, 12, f"=IFERROR(G{pm_tot}/E{pm_tot},0)").number_format = "0.0%"
    for c in range(1, 13):
        ws_ps.cell(pm_tot, c).font = FONT_BOLD
        ws_ps.cell(pm_tot, c).fill = FILL_ZEBRA

    # Status Breakdown Sub-Table (rows 15-20)
    ws_ps.cell(14, 1, "Transaction Status Distribution").font = FONT_SEC_HDR
    style_table_header(ws_ps, 15, 1, ["Status", "Txn_Count", "Volume_Share", "Total_Value_USD", "Value_Share", "Avg_Ticket_USD"])
    statuses_list = ["SUCCESS", "FAILED", "REVERSED", "PENDING"]
    for i, st in enumerate(statuses_list, start=16):
        ws_ps.cell(i, 1, st)
        ws_ps.cell(i, 2, f'=COUNTIF(Cleaned_Transactions!$H${clean_start}:$H${clean_end},A{i})').number_format = "#,##0"
        ws_ps.cell(i, 3, f"=IFERROR(B{i}/SUM($B$16:$B$19),0)").number_format = "0.0%"
        ws_ps.cell(i, 4, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$H${clean_start}:$H${clean_end},A{i})').number_format = "$#,##0.00"
        ws_ps.cell(i, 5, f"=IFERROR(D{i}/SUM($D$16:$D$19),0)").number_format = "0.0%"
        ws_ps.cell(i, 6, f'=IFERROR(AVERAGEIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$H${clean_start}:$H${clean_end},A{i}),0)').number_format = "$#,##0.00"

    # Failure Reasons Pareto Sub-Table (rows 23-32)
    ws_ps.cell(22, 1, "Failed Transaction Root-Cause Distribution").font = FONT_SEC_HDR
    style_table_header(ws_ps, 23, 1, ["Failure_Reason", "Failed_Count", "Failure_Share", "Failed_Value_USD", "Avg_Failed_Ticket", "Category_Bucket"])
    reasons_list = [
        ("Insufficient Funds", "Customer Balance / Risk"),
        ("Issuer Bank Timeout", "Technical / Infrastructure"),
        ("Authentication / 3DS Failed", "Auth Friction"),
        ("Gateway Network Error", "Technical / Infrastructure"),
        ("Card Expired / Invalid CVV", "Auth Friction"),
        ("Daily Limit Exceeded", "Customer Balance / Risk"),
        ("Risk Rule Declined", "Customer Balance / Risk"),
        ("Bank Server Maintenance", "Technical / Infrastructure"),
    ]
    for i, (reason, bucket) in enumerate(reasons_list, start=24):
        ws_ps.cell(i, 1, reason)
        ws_ps.cell(i, 2, f'=COUNTIFS(Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED",Cleaned_Transactions!$I${clean_start}:$I${clean_end},A{i})').number_format = "#,##0"
        ws_ps.cell(i, 3, f"=IFERROR(B{i}/SUM($B$24:$B$31),0)").number_format = "0.0%"
        ws_ps.cell(i, 4, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED",Cleaned_Transactions!$I${clean_start}:$I${clean_end},A{i})').number_format = "$#,##0.00"
        ws_ps.cell(i, 5, f"=IFERROR(D{i}/B{i},0)").number_format = "$#,##0.00"
        ws_ps.cell(i, 6, bucket)
    ws_ps.conditional_formatting.add(
        f"L{pm_start}:L{pm_end}",
        ColorScaleRule(start_type="min", start_color="DCFCE7", mid_type="percentile", mid_value=50, mid_color="FEF3C7", end_type="max", end_color="FCA5A5"),
    )

    # =========================================================================
    # 6. Refund_Analysis
    # =========================================================================
    ws_ref = sheets["Refund_Analysis"]
    style_banner(
        ws_ref,
        11,
        "PayPulse — Refund & Turnaround SLA Analysis",
        f"Linked refund records ({n_ref:,} sample refunds) enriched via XLOOKUP with Turnaround Hours & Reason Summary",
    )
    ref_headers = [
        "Refund_ID", "Transaction_ID", "Refund_Amount_USD", "Refund_Type",
        "Refund_Reason", "Refund_Status", "Initiated_At", "Completed_At",
        "Turnaround_Hours", "Merchant_Category", "Original_Amount_USD",
    ]
    style_table_header(ws_ref, 4, 1, ref_headers)
    for idx, row in enumerate(sample["refunds"].itertuples(index=False), start=ref_start):
        ws_ref.cell(idx, 1, row.refund_id)
        ws_ref.cell(idx, 2, row.transaction_id)
        ws_ref.cell(idx, 3, float(row.refund_amount)).number_format = "$#,##0.00"
        ws_ref.cell(idx, 4, row.refund_type)
        ws_ref.cell(idx, 5, row.refund_reason)
        ws_ref.cell(idx, 6, row.refund_status)
        ws_ref.cell(idx, 7, pd.Timestamp(row.initiated_at).to_pydatetime()).number_format = "yyyy-mm-dd hh:mm"
        if pd.notna(row.completed_at):
            ws_ref.cell(idx, 8, pd.Timestamp(row.completed_at).to_pydatetime()).number_format = "yyyy-mm-dd hh:mm"
        else:
            ws_ref.cell(idx, 8, "")
        ws_ref.cell(idx, 9, f'=IF(H{idx}="","",ROUND((H{idx}-G{idx})*24,1))').number_format = "0.0"
        ws_ref.cell(
            idx,
            10,
            f'=IFERROR(_xlfn.XLOOKUP(B{idx},Cleaned_Transactions!$A${clean_start}:$A${clean_end},Cleaned_Transactions!$R${clean_start}:$R${clean_end},"Unknown"),"Unknown")',
        )
        ws_ref.cell(
            idx,
            11,
            f'=IFERROR(_xlfn.XLOOKUP(B{idx},Cleaned_Transactions!$A${clean_start}:$A${clean_end},Cleaned_Transactions!$G${clean_start}:$G${clean_end},0),0)',
        ).number_format = "$#,##0.00"

    # Refund Reason Summary Table to the right (Cols M-Q)
    ws_ref.cell(3, 13, "Refund Summary by Reason (Processed Only)").font = FONT_SEC_HDR
    style_table_header(ws_ref, 4, 13, ["Refund_Reason", "Processed_Count", "Processed_Value_USD", "Avg_Refund_USD", "Share_of_Value"])
    ref_reasons = [
        "Customer Return", "Order Cancelled", "Duplicate Charge",
        "Service Not Delivered", "Partial Adjustment", "Merchant Billing Error",
    ]
    for i, rr in enumerate(ref_reasons, start=5):
        ws_ref.cell(i, 13, rr)
        ws_ref.cell(i, 14, f'=COUNTIFS($E${ref_start}:$E${ref_end},M{i},$F${ref_start}:$F${ref_end},"PROCESSED")').number_format = "#,##0"
        ws_ref.cell(i, 15, f'=SUMIFS($C${ref_start}:$C${ref_end},$E${ref_start}:$E${ref_end},M{i},$F${ref_start}:$F${ref_end},"PROCESSED")').number_format = "$#,##0.00"
        ws_ref.cell(i, 16, f"=IFERROR(O{i}/N{i},0)").number_format = "$#,##0.00"
        ws_ref.cell(i, 17, f"=IFERROR(O{i}/SUM($O$5:$O$10),0)").number_format = "0.0%"
    ws_ref.cell(11, 13, "TOTAL PROCESSED").font = FONT_BOLD
    ws_ref.cell(11, 14, "=SUM(N5:N10)").number_format = "#,##0"
    ws_ref.cell(11, 15, "=SUM(O5:O10)").number_format = "$#,##0.00"
    ws_ref.cell(11, 16, "=IFERROR(O11/N11,0)").number_format = "$#,##0.00"
    ws_ref.cell(11, 17, "=SUM(Q5:Q10)").number_format = "0.0%"
    for col in range(13, 18):
        ws_ref.cell(11, col).font = FONT_BOLD
        ws_ref.cell(11, col).fill = FILL_ZEBRA
    ws_ref.freeze_panes = "A5"

    # =========================================================================
    # 7. Monthly_Summary (12 Calendar Months, MoM Growth, 3M Rolling Avg)
    # =========================================================================
    ws_mon = sheets["Monthly_Summary"]
    style_banner(
        ws_mon,
        12,
        "PayPulse — 12-Month Transaction & Growth Summary (2025-12 to 2026-11)",
        "Live SUMIFS / COUNTIFS / AVERAGEIFS monthly time-series with MoM growth, 3-month rolling TPV, and full-warehouse reconciliation",
    )
    mon_headers = [
        "Year_Month", "Total_Txns", "Success_Txns", "Failed_Txns", "Reversed_Txns",
        "Total_Value_USD", "Settled_Value_USD", "Avg_Ticket_USD",
        "Success_Rate", "Failure_Rate", "MoM_Value_Growth", "Rolling_3M_Avg_TPV",
    ]
    style_table_header(ws_mon, 4, 1, mon_headers)
    months = [
        "2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05",
        "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11",
    ]
    for idx, ym in enumerate(months, start=5):
        ws_mon.cell(idx, 1, ym)
        ws_mon.cell(idx, 2, f'=COUNTIF(Cleaned_Transactions!$N${clean_start}:$N${clean_end},A{idx})').number_format = "#,##0"
        ws_mon.cell(idx, 3, f'=COUNTIFS(Cleaned_Transactions!$N${clean_start}:$N${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "#,##0"
        ws_mon.cell(idx, 4, f'=COUNTIFS(Cleaned_Transactions!$N${clean_start}:$N${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED")').number_format = "#,##0"
        ws_mon.cell(idx, 5, f'=COUNTIFS(Cleaned_Transactions!$N${clean_start}:$N${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"REVERSED")').number_format = "#,##0"
        ws_mon.cell(idx, 6, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$N${clean_start}:$N${clean_end},A{idx})').number_format = "$#,##0.00"
        ws_mon.cell(idx, 7, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$N${clean_start}:$N${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "$#,##0.00"
        ws_mon.cell(idx, 8, f'=IFERROR(AVERAGEIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$N${clean_start}:$N${clean_end},A{idx}),0)').number_format = "$#,##0.00"
        ws_mon.cell(idx, 9, f"=IFERROR(C{idx}/B{idx},0)").number_format = "0.0%"
        ws_mon.cell(idx, 10, f"=IFERROR(D{idx}/B{idx},0)").number_format = "0.0%"
        if idx == 5:
            ws_mon.cell(idx, 11, 0.0).number_format = "+0.0%;-0.0%;0.0%"
            ws_mon.cell(idx, 12, f"=F{idx}").number_format = "$#,##0.00"
        else:
            ws_mon.cell(idx, 11, f"=IFERROR((F{idx}-F{idx-1})/F{idx-1},0)").number_format = "+0.0%;-0.0%;0.0%"
            start_roll = max(5, idx - 2)
            ws_mon.cell(idx, 12, f"=AVERAGE(F{start_roll}:F{idx})").number_format = "$#,##0.00"
    ws_mon.cell(17, 1, "12-MONTH TOTAL")
    for c in (2, 3, 4, 5):
        ws_mon.cell(17, c, f"=SUM({get_column_letter(c)}5:{get_column_letter(c)}16)").number_format = "#,##0"
    for c in (6, 7):
        ws_mon.cell(17, c, f"=SUM({get_column_letter(c)}5:{get_column_letter(c)}16)").number_format = "$#,##0.00"
    ws_mon.cell(17, 8, "=IFERROR(F17/B17,0)").number_format = "$#,##0.00"
    ws_mon.cell(17, 9, "=IFERROR(C17/B17,0)").number_format = "0.0%"
    ws_mon.cell(17, 10, "=IFERROR(D17/B17,0)").number_format = "0.0%"
    ws_mon.cell(17, 11, "=IFERROR((F16-F5)/F5,0)").number_format = "+0.0%;-0.0%;0.0%"
    ws_mon.cell(17, 12, "=AVERAGE(F5:F16)").number_format = "$#,##0.00"
    for c in range(1, 13):
        ws_mon.cell(17, c).font = FONT_BOLD
        ws_mon.cell(17, c).fill = FILL_ZEBRA

    ws_mon.conditional_formatting.add(
        "K6:K16",
        CellIsRule(operator="greaterThan", formula=["0"], fill=FILL_GREEN, font=Font(color=GREEN_TXT, bold=True)),
    )
    ws_mon.conditional_formatting.add(
        "K6:K16",
        CellIsRule(operator="lessThan", formula=["0"], fill=FILL_RED, font=Font(color=RED_TXT, bold=True)),
    )

    # Full 150,000-Row PostgreSQL Warehouse Reconciliation Block (rows 20-34)
    ws_mon.cell(19, 1, "Full PostgreSQL Warehouse Reference (150,000 Cleaned Synthetic Transactions)").font = FONT_SEC_HDR
    style_table_header(ws_mon, 20, 1, ["Year_Month", "Full_Txns", "Full_Success_Txns", "Full_Failed_Txns", "Full_TPV_USD", "Full_Settled_USD", "Full_Success_Rate", "Full_Failure_Rate"])
    full_mon = (
        enriched.groupby("year_month")
        .agg(
            txns=("transaction_id", "count"),
            succ=("status", lambda s: int((s == "SUCCESS").sum())),
            fail=("status", lambda s: int((s == "FAILED").sum())),
            tpv=("amount", "sum"),
            settled=("amount", lambda s: float(s[enriched.loc[s.index, "status"] == "SUCCESS"].sum())),
        )
        .reindex(months)
    )
    for idx, ym in enumerate(months, start=21):
        r = full_mon.loc[ym]
        ws_mon.cell(idx, 1, ym)
        ws_mon.cell(idx, 2, int(r["txns"])).number_format = "#,##0"
        ws_mon.cell(idx, 3, int(r["succ"])).number_format = "#,##0"
        ws_mon.cell(idx, 4, int(r["fail"])).number_format = "#,##0"
        ws_mon.cell(idx, 5, round(float(r["tpv"]), 2)).number_format = "$#,##0.00"
        ws_mon.cell(idx, 6, round(float(r["settled"]), 2)).number_format = "$#,##0.00"
        ws_mon.cell(idx, 7, f"=IFERROR(C{idx}/B{idx},0)").number_format = "0.00%"
        ws_mon.cell(idx, 8, f"=IFERROR(D{idx}/B{idx},0)").number_format = "0.00%"
    ws_mon.cell(33, 1, "WAREHOUSE TOTAL")
    for c in (2, 3, 4):
        ws_mon.cell(33, c, f"=SUM({get_column_letter(c)}21:{get_column_letter(c)}32)").number_format = "#,##0"
    for c in (5, 6):
        ws_mon.cell(33, c, f"=SUM({get_column_letter(c)}21:{get_column_letter(c)}32)").number_format = "$#,##0.00"
    ws_mon.cell(33, 7, "=IFERROR(C33/B33,0)").number_format = "0.00%"
    ws_mon.cell(33, 8, "=IFERROR(D33/B33,0)").number_format = "0.00%"
    for c in range(1, 9):
        ws_mon.cell(33, c).font = FONT_BOLD
        ws_mon.cell(33, c).fill = FILL_CARD

    # =========================================================================
    # 8. Pivot_Analysis (Multi-Dimensional Formula Cross-Tabs + Pivot Guide)
    # =========================================================================
    ws_piv = sheets["Pivot_Analysis"]
    style_banner(
        ws_piv,
        10,
        "PayPulse — Multi-Dimensional Pivot Matrices & Hourly Failure Heatmap",
        "Live SUMIFS / COUNTIFS cross-tabulations mirroring Excel Pivot Tables + Slicer configuration guide",
    )
    # Matrix 1: Merchant Category x Status & Value (Rows 5-15)
    ws_piv.cell(4, 1, "Pivot Matrix 1: Merchant Category Performance").font = FONT_SEC_HDR
    style_table_header(ws_piv, 5, 1, ["Merchant_Category", "Total_Txns", "Success_Txns", "Failed_Txns", "Total_Value_USD", "Settled_Value_USD", "Failure_Rate", "Value_Share"])
    cats = sorted(sample["merchants"]["merchant_category"].unique().tolist())
    for idx, cat in enumerate(cats, start=6):
        ws_piv.cell(idx, 1, cat)
        ws_piv.cell(idx, 2, f'=COUNTIF(Cleaned_Transactions!$R${clean_start}:$R${clean_end},A{idx})').number_format = "#,##0"
        ws_piv.cell(idx, 3, f'=COUNTIFS(Cleaned_Transactions!$R${clean_start}:$R${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "#,##0"
        ws_piv.cell(idx, 4, f'=COUNTIFS(Cleaned_Transactions!$R${clean_start}:$R${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED")').number_format = "#,##0"
        ws_piv.cell(idx, 5, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$R${clean_start}:$R${clean_end},A{idx})').number_format = "$#,##0.00"
        ws_piv.cell(idx, 6, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$R${clean_start}:$R${clean_end},A{idx},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "$#,##0.00"
        ws_piv.cell(idx, 7, f"=IFERROR(D{idx}/B{idx},0)").number_format = "0.0%"
        ws_piv.cell(idx, 8, f"=IFERROR(E{idx}/SUM($E$6:$E${5+len(cats)}),0)").number_format = "0.0%"
    cat_end = 5 + len(cats)

    # Matrix 2: Payment Method x Channel Value Cross-Tab (Rows 19-27)
    ws_piv.cell(18, 1, "Pivot Matrix 2: Payment Method × Channel Transaction Value (USD)").font = FONT_SEC_HDR
    ch_cols = ["Mobile App (iOS)", "Mobile App (Android)", "Web Checkout", "POS Terminal", "API / Recurring"]
    style_table_header(ws_piv, 19, 1, ["Payment_Method"] + ch_cols + ["Row_Total"])
    for idx, pm_name in enumerate(sample["payment_methods"]["method_name"].tolist(), start=20):
        ws_piv.cell(idx, 1, pm_name)
        for c_off, ch_name in enumerate(ch_cols, start=2):
            ws_piv.cell(
                idx,
                c_off,
                f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$Q${clean_start}:$Q${clean_end},$A{idx},Cleaned_Transactions!$J${clean_start}:$J${clean_end},{get_column_letter(c_off)}$19)',
            ).number_format = "$#,##0"
        ws_piv.cell(idx, 7, f"=SUM(B{idx}:F{idx})").number_format = "$#,##0"

    # Matrix 3: Hourly Volume & Failure Rate Profile (Rows 30-55)
    ws_piv.cell(29, 1, "Pivot Matrix 3: Hourly Transaction Volume & Failure Heatmap (0-23h)").font = FONT_SEC_HDR
    style_table_header(ws_piv, 30, 1, ["Hour_0_23", "Txn_Volume", "Failed_Txns", "Total_Value_USD", "Failure_Rate", "Operating_Window"])
    for hr in range(24):
        r = 31 + hr
        ws_piv.cell(r, 1, hr)
        ws_piv.cell(r, 2, f"=COUNTIF(Cleaned_Transactions!$O${clean_start}:$O${clean_end},A{r})").number_format = "#,##0"
        ws_piv.cell(r, 3, f'=COUNTIFS(Cleaned_Transactions!$O${clean_start}:$O${clean_end},A{r},Cleaned_Transactions!$H${clean_start}:$H${clean_end},"FAILED")').number_format = "#,##0"
        ws_piv.cell(r, 4, f"=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$O${clean_start}:$O${clean_end},A{r})").number_format = "$#,##0"
        ws_piv.cell(r, 5, f"=IFERROR(C{r}/B{r},0)").number_format = "0.0%"
        ws_piv.cell(
            r,
            6,
            f'=_xlfn.IFS(AND(A{r}>=1,A{r}<=3),"Overnight Maintenance",AND(A{r}>=11,A{r}<=14),"Midday Peak",AND(A{r}>=19,A{r}<=22),"Evening Rush",TRUE,"Standard")',
        )
    ws_piv.conditional_formatting.add(
        "E31:E54",
        ColorScaleRule(start_type="min", start_color="DCFCE7", mid_type="percentile", mid_value=50, mid_color="FEF3C7", end_type="max", end_color="FCA5A5"),
    )

    # =========================================================================
    # 9. Payment_Dashboard (Executive Visuals, KPI Cards, Data Validation Explorer)
    # =========================================================================
    ws_dash = sheets["Payment_Dashboard"]
    ws_dash.views.sheetView[0].showGridLines = False
    style_banner(
        ws_dash,
        14,
        "PayPulse — Executive Digital Payments Intelligence Dashboard",
        "Interactive Fintech Analytics Control Center | Live Formula KPIs + Data Validation Explorers + Full 150k PostgreSQL Warehouse Benchmarks (100% Synthetic Data)",
    )

    # Row 4-7: 6 Executive KPI Cards (driven dynamically from Monthly_Summary / Refund_Analysis)
    kpi_cards = [
        (1, 2, "EXCEL SAMPLE TXNS", "=Monthly_Summary!B17", "#,##0"),
        (3, 4, "SAMPLE TOTAL TPV", "=Monthly_Summary!F17", "$#,##0"),
        (5, 6, "SUCCESS RATE", "=Monthly_Summary!I17", "0.0%"),
        (7, 8, "FAILURE RATE", "=Monthly_Summary!J17", "0.0%"),
        (9, 10, "AVG TICKET (ATV)", "=Monthly_Summary!H17", "$#,##0.00"),
        (11, 12, "PROCESSED REFUNDS", "=Refund_Analysis!O11", "$#,##0"),
        (13, 14, "FULL WAREHOUSE TPV (150k)", "=Monthly_Summary!E33", "$#,##0"),
    ]
    ws_dash.row_dimensions[4].height = 18
    ws_dash.row_dimensions[5].height = 30
    for c_start, c_end, label, formula, num_fmt in kpi_cards:
        ws_dash.merge_cells(start_row=4, start_column=c_start, end_row=4, end_column=c_end)
        ws_dash.merge_cells(start_row=5, start_column=c_start, end_row=5, end_column=c_end)
        lbl_cell = ws_dash.cell(4, c_start, label)
        val_cell = ws_dash.cell(5, c_start, formula)
        lbl_cell.font = FONT_KPI_LBL
        val_cell.font = FONT_KPI_VAL
        val_cell.number_format = num_fmt
        lbl_cell.alignment = Alignment(horizontal="center", vertical="center")
        val_cell.alignment = Alignment(horizontal="center", vertical="center")
        for r in (4, 5):
            for c in range(c_start, c_end + 1):
                ws_dash.cell(r, c).fill = FILL_CARD
                ws_dash.cell(r, c).border = CARD_BORDER

    # Row 7-11: Interactive Data Validation Explorer (Payment Method + Merchant Category)
    ws_dash.cell(7, 1, "Interactive Slice Explorer (Use Dropdown Selectors in Highlighted Cells)").font = FONT_SEC_HDR

    # Dropdown 1: Payment Method (Cell C8)
    ws_dash.cell(8, 1, "Select Payment Method:").font = FONT_BOLD
    ws_dash.merge_cells("A8:B8")
    pm_sel = ws_dash.cell(8, 3, "Net Banking")
    pm_sel.font = Font(name="Calibri", size=11, bold=True, color=ACCENT_BLUE)
    pm_sel.fill = FILL_AMBER
    pm_sel.border = CELL_BORDER
    ws_dash.merge_cells("C8:E8")
    dv_pm = DataValidation(type="list", formula1=f"=Payment_Status!$B${pm_start}:$B${pm_end}", allow_blank=False)
    ws_dash.add_data_validation(dv_pm)
    dv_pm.add("C8")

    style_table_header(ws_dash, 9, 1, ["Selected Method Metric", "Value", "Rail Category", "Base Fee %", "Platform Comparison"])
    ws_dash.cell(10, 1, "Transaction Volume").font = FONT_BOLD
    ws_dash.cell(10, 2, f'=IFERROR(_xlfn.XLOOKUP($C$8,Payment_Status!$B${pm_start}:$B${pm_end},Payment_Status!$E${pm_start}:$E${pm_end},0),0)').number_format = "#,##0"
    ws_dash.cell(10, 3, f'=IFERROR(_xlfn.XLOOKUP($C$8,Payment_Status!$B${pm_start}:$B${pm_end},Payment_Status!$C${pm_start}:$C${pm_end},""),"")')
    ws_dash.cell(10, 4, f'=IFERROR(_xlfn.XLOOKUP($C$8,Payment_Status!$B${pm_start}:$B${pm_end},Payment_Status!$D${pm_start}:$D${pm_end},0),0)').number_format = "0.00%"
    ws_dash.cell(10, 5, f'=IF(B11>Monthly_Summary!$J$17,"ABOVE AVG FAILURE RISK","HEALTHY RELIABILITY")').font = FONT_BOLD

    ws_dash.cell(11, 1, "Failure Rate (%)").font = FONT_BOLD
    ws_dash.cell(11, 2, f'=IFERROR(_xlfn.XLOOKUP($C$8,Payment_Status!$B${pm_start}:$B${pm_end},Payment_Status!$L${pm_start}:$L${pm_end},0),0)').number_format = "0.0%"
    ws_dash.cell(11, 3, "Total Value (USD)")
    ws_dash.cell(11, 4, f'=IFERROR(_xlfn.XLOOKUP($C$8,Payment_Status!$B${pm_start}:$B${pm_end},Payment_Status!$I${pm_start}:$I${pm_end},0),0)').number_format = "$#,##0"
    ws_dash.cell(11, 5, f'=IFERROR(_xlfn.XLOOKUP($C$8,Payment_Status!$B${pm_start}:$B${pm_end},Payment_Status!$J${pm_start}:$J${pm_end},0),0)').number_format = '"Failed: "$#,##0'

    # Dropdown 2: Merchant Category (Cell I8)
    ws_dash.cell(8, 7, "Select Merchant Category:").font = FONT_BOLD
    ws_dash.merge_cells("G8:H8")
    cat_sel = ws_dash.cell(8, 9, "E-Commerce")
    cat_sel.font = Font(name="Calibri", size=11, bold=True, color=ACCENT_BLUE)
    cat_sel.fill = FILL_AMBER
    cat_sel.border = CELL_BORDER
    ws_dash.merge_cells("I8:K8")
    dv_cat = DataValidation(type="list", formula1=f"=Pivot_Analysis!$A$6:$A${cat_end}", allow_blank=False)
    ws_dash.add_data_validation(dv_cat)
    dv_cat.add("I8")

    style_table_header(ws_dash, 9, 7, ["Selected Category Metric", "Value", "Settled Value", "Failure Rate", "TPV Share"])
    ws_dash.cell(10, 7, "Category Transactions").font = FONT_BOLD
    ws_dash.cell(10, 8, f'=COUNTIF(Cleaned_Transactions!$R${clean_start}:$R${clean_end},$I$8)').number_format = "#,##0"
    ws_dash.cell(10, 9, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$R${clean_start}:$R${clean_end},$I$8,Cleaned_Transactions!$H${clean_start}:$H${clean_end},"SUCCESS")').number_format = "$#,##0"
    ws_dash.cell(10, 10, f'=IFERROR(INDEX(Pivot_Analysis!$G$6:$G${cat_end},MATCH($I$8,Pivot_Analysis!$A$6:$A${cat_end},0)),0)').number_format = "0.0%"
    ws_dash.cell(10, 11, f'=IFERROR(INDEX(Pivot_Analysis!$H$6:$H${cat_end},MATCH($I$8,Pivot_Analysis!$A$6:$A${cat_end},0)),0)').number_format = "0.0%"

    ws_dash.cell(11, 7, "Category Total Value").font = FONT_BOLD
    ws_dash.cell(11, 8, f'=SUMIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$R${clean_start}:$R${clean_end},$I$8)').number_format = "$#,##0"
    ws_dash.cell(11, 9, "Avg Ticket (USD)")
    ws_dash.cell(11, 10, f'=IFERROR(AVERAGEIFS(Cleaned_Transactions!$G${clean_start}:$G${clean_end},Cleaned_Transactions!$R${clean_start}:$R${clean_end},$I$8),0)').number_format = "$#,##0.00"
    ws_dash.cell(11, 11, "Live SUMIFS/INDEX-MATCH")

    # Full 150k Warehouse Reference Snapshot Table (Rows 8-11, Cols M-N)
    ws_dash.cell(8, 13, "Full 150k PG Warehouse KPIs").font = FONT_BOLD
    ws_dash.merge_cells("M8:N8")
    fk = sample["full_kpis"]
    wh_snap = [
        ("Success Rate (150k)", "=Monthly_Summary!G33", "0.00%"),
        ("Failure Rate (150k)", "=Monthly_Summary!H33", "0.00%"),
        ("Settled TPV (150k)", "=Monthly_Summary!F33", "$#,##0"),
    ]
    for offset, (k_lbl, k_f, k_fmt) in enumerate(wh_snap, start=9):
        ws_dash.cell(offset, 13, k_lbl).font = FONT_KPI_LBL
        c_v = ws_dash.cell(offset, 14, k_f)
        c_v.font = FONT_BOLD
        c_v.number_format = k_fmt

    # --- 4 Embedded Charts on Payment_Dashboard ---
    # Chart 1: Monthly TPV & Settled Value Trend (Bar Chart)
    ch1 = BarChart()
    ch1.type = "col"
    ch1.style = 10
    ch1.title = "Monthly Attempted vs Settled TPV (Full 150k Warehouse)"
    ch1.y_axis.title = "USD"
    ch1.x_axis.title = "Month"
    data1 = Reference(ws_mon, min_col=5, max_col=6, min_row=20, max_row=32)
    cats1 = Reference(ws_mon, min_col=1, min_row=21, max_row=32)
    ch1.add_data(data1, titles_from_data=True)
    ch1.set_categories(cats1)
    ch1.width = 18
    ch1.height = 10
    ws_dash.add_chart(ch1, "A13")

    # Chart 2: Failure Rate by Payment Method (Horizontal Bar)
    ch2 = BarChart()
    ch2.type = "bar"
    ch2.style = 11
    ch2.title = "Failure Rate (%) by Payment Method (Live Excel Model)"
    ch2.x_axis.title = "Failure Rate"
    data2 = Reference(ws_ps, min_col=12, max_col=12, min_row=4, max_row=pm_end)
    cats2 = Reference(ws_ps, min_col=2, min_row=5, max_row=pm_end)
    ch2.add_data(data2, titles_from_data=True)
    ch2.set_categories(cats2)
    ch2.legend = None
    ch2.width = 17
    ch2.height = 10
    ws_dash.add_chart(ch2, "H13")

    # Chart 3: Merchant Category Total Value (Bar Chart)
    ch3 = BarChart()
    ch3.type = "col"
    ch3.style = 12
    ch3.title = "Transaction Value by Merchant Category"
    ch3.y_axis.title = "USD"
    data3 = Reference(ws_piv, min_col=5, max_col=5, min_row=5, max_row=cat_end)
    cats3 = Reference(ws_piv, min_col=1, min_row=6, max_row=cat_end)
    ch3.add_data(data3, titles_from_data=True)
    ch3.set_categories(cats3)
    ch3.legend = None
    ch3.width = 18
    ch3.height = 10
    ws_dash.add_chart(ch3, "A30")

    # Chart 4: Hourly Failure Rate Trend (Line Chart)
    ch4 = LineChart()
    ch4.style = 13
    ch4.title = "Hourly Payment Failure Rate Profile (0-23h)"
    ch4.y_axis.title = "Failure Rate"
    ch4.x_axis.title = "Hour of Day"
    data4 = Reference(ws_piv, min_col=5, max_col=5, min_row=30, max_row=54)
    cats4 = Reference(ws_piv, min_col=1, min_row=31, max_row=54)
    ch4.add_data(data4, titles_from_data=True)
    ch4.set_categories(cats4)
    ch4.legend = None
    ch4.width = 17
    ch4.height = 10
    ws_dash.add_chart(ch4, "H30")

    # =========================================================================
    # 10. Formula_Guide (Complete Audit & Documentation of All Excel Techniques)
    # =========================================================================
    ws_fg = sheets["Formula_Guide"]
    style_banner(
        ws_fg,
        5,
        "PayPulse — Advanced Excel Formula & Architecture Reference Guide",
        "Complete inventory of formulas, lookup logic, conditional formatting, data validation, and Pivot Table setup",
    )
    style_table_header(ws_fg, 4, 1, ["Excel Feature / Function", "Worksheet & Sample Cell", "Exact Formula Pattern", "Business / Analytical Purpose", "Validation Notes"])
    guide_rows = [
        ("XLOOKUP", "Cleaned_Transactions!Q5, R5; Refund_Analysis!J5; Payment_Dashboard!B10", '=XLOOKUP(E5, Payment_Status!$A$5:$A$11, Payment_Status!$B$5:$B$11, "Unknown")', "Enriches transaction facts with Payment Method, Merchant Category & dynamic dashboard dropdown lookups", "Stored with _xlfn.XLOOKUP OOXML prefix for native Excel 365/2024 evaluation"),
        ("INDEX-MATCH", "Cleaned_Transactions!S5; Payment_Dashboard!J10", '=INDEX(Customer_Analysis!$C$5:$C$254, MATCH(C5, Customer_Analysis!$A$5:$A$254, 0))', "Dynamic left/right dimension lookup for Customer Segment and Category failure rate without column-order fragility", "Wrapped in IFERROR for safe fallback handling"),
        ("SUMIFS", "Customer_Analysis!I5; Merchant_Analysis!J5, K5; Monthly_Summary!F5, G5; Pivot_Analysis!B20", '=SUMIFS(Cleaned_Transactions!$G$5:$G$2604, Cleaned_Transactions!$D$5:$D$2604, A5, Cleaned_Transactions!$H$5:$H$2604, "SUCCESS")', "Multi-criteria TPV, Settled Value, Failed Value, and Method × Channel cross-tab aggregation", "Matches PostgreSQL SUM(amount) FILTER (WHERE ...) definitions"),
        ("COUNTIFS / COUNTIF", "Raw_Transactions!N5; Payment_Status!F5:H11; Monthly_Summary!B5:E16", '=COUNTIFS(Cleaned_Transactions!$E$5:$E$2604, A5, Cleaned_Transactions!$H$5:$H$2604, "FAILED")', "Duplicate reference ID flagging, status breakdown counts, and hourly failure volume counts", "Reconciles 100% with SQL conditional counts"),
        ("AVERAGEIFS", "Customer_Analysis!J5; Merchant_Analysis!L5; Monthly_Summary!H5; Payment_Dashboard!J11", '=IFERROR(AVERAGEIFS(Cleaned_Transactions!$G$5:$G$2604, Cleaned_Transactions!$N$5:$N$2604, A5), 0)', "Computes Average Transaction Value (ATV) per customer, merchant, month, and selected category", "IFERROR prevents #DIV/0! when slice count is zero"),
        ("IF & IFS", "Raw_Transactions!O5; Cleaned_Transactions!T5, U5; Customer_Analysis!M5; Pivot_Analysis!F31", '=IFS(G5<25,"Micro (<$25)", G5<75,"Small ($25-$75)", G5<200,"Medium ($75-$200)", G5<500,"High ($200-$500)", TRUE,"Enterprise ($500+)")', "Multi-tier customer segmentation, ticket-size bucketing, data-quality triage, and operating-window tagging", "Stored with _xlfn.IFS OOXML prefix for Excel 2024 compatibility"),
        ("IFERROR", "Applied across all division, lookup & MoM growth formulas", '=IFERROR((F6-F5)/F5, 0)', "Guarantees zero #DIV/0! or #N/A errors during interactive filtering or zero-volume slices", "Verified zero error cells across all 10 tabs"),
        ("SUMPRODUCT", "Merchant_Analysis!F155 & E157", '=SUMPRODUCT(F5:F154, K5:K154) / SUM(K5:K154)', "Computes value-weighted average Merchant Discount Rate (MDR %) and total estimated settled gross MDR revenue", "Avoids helper-column bloat for portfolio-level fee math"),
        ("RANK.EQ", "Customer_Analysis!L5; Merchant_Analysis!O5", '=RANK.EQ(J5, $J$5:$J$154, 0)', "Dynamic descending ranking of Customers by spend and Merchants by Total Payment Value", "Enables Pareto Top-N merchant concentration tracking"),
        ("TEXT & Date/Time Functions", "Cleaned_Transactions!N5, O5, P5; Refund_Analysis!I5", '=TEXT(F5,"yyyy-mm"), =HOUR(F5), =TEXT(F5,"ddd"), =ROUND((H5-G5)*24,1)', "Extracts Year-Month, Hour-of-Day, Day-of-Week, and Refund Turnaround Hours from raw timestamps", "Powers Monthly_Summary and Hourly Failure Heatmap"),
        ("Statistical Outlier Formula (IQR)", "Cleaned_Transactions!U5", '=IF(G5>(QUARTILE($G$5:$G$2604,3)+3*(QUARTILE(...)-QUARTILE(...))),"UNUSUAL_HIGH_VALUE","NORMAL")', "Interpretable extreme upper-fence (Q3 + 3×IQR) high-value anomaly flag for triage", "Explicitly flags UNUSUAL statistical outliers — NOT confirmed fraud"),
        ("Conditional Formatting", "Raw_Transactions, Cleaned_Transactions, Customer_Analysis, Merchant_Analysis, Payment_Status, Monthly_Summary, Pivot_Analysis", "Data Bars, 3-Color Green-Amber-Red Scales, and Threshold Highlighting Rules", "Visually surfaces high-failure merchants (>18%), negative MoM growth, overnight/evening failure peaks, and anomaly flags", "Automatically updates when source data changes"),
        ("Data Validation Dropdowns", "Payment_Dashboard!C8 & Payment_Dashboard!I8", "List validation bound to Payment_Status!$B$5:$B$11 and Pivot_Analysis!$A$6:$A$15", "Allows business users to slice Payment Method and Merchant Category KPIs interactively", "No macros/VBA required — safe across corporate Excel policies"),
        ("Pivot Table Source Guide", "Cleaned_Transactions!A4:U2604 & Pivot_Analysis", "Insert -> PivotTable -> Range Cleaned_Transactions!$A$4:$U$2604 + Insert Slicers (Year_Month, Payment_Method_Name, Merchant_Category, Status)", "Pivot_Analysis replicates 3 core Pivot views via live SUMIFS/COUNTIFS while Cleaned_Transactions is structured as a flat Pivot-ready fact table", "Supports native Excel PivotTables + Timelines without restructuring"),
    ]
    for idx, row_vals in enumerate(guide_rows, start=5):
        ws_fg.row_dimensions[idx].height = 36
        for c_i, val in enumerate(row_vals, start=1):
            cell = ws_fg.cell(idx, c_i)
            if isinstance(val, str) and val.startswith("="):
                cell.value = " " + val
            else:
                cell.value = val
            cell.font = FONT_BOLD if c_i == 1 else FONT_BODY
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            cell.border = CELL_BORDER
            if idx % 2 == 1:
                cell.fill = FILL_ZEBRA

    # Auto-fit columns cleanly across all sheets
    for name, ws in sheets.items():
        if name == "Payment_Dashboard":
            for c_i in range(1, 15):
                ws.column_dimensions[get_column_letter(c_i)].width = 16
        elif name == "Formula_Guide":
            ws.column_dimensions["A"].width = 24
            ws.column_dimensions["B"].width = 30
            ws.column_dimensions["C"].width = 48
            ws.column_dimensions["D"].width = 44
            ws.column_dimensions["E"].width = 36
        else:
            auto_fit_columns(ws)

    EXCEL_DIR.mkdir(parents=True, exist_ok=True)
    out_path = EXCEL_DIR / "PayPulse_Payments_Intelligence.xlsx"
    wb.save(out_path)
    print(f"[PayPulse Excel] Saved 10-sheet workbook to {out_path}")


if __name__ == "__main__":
    build_workbook()

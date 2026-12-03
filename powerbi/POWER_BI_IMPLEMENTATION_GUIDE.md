# PayPulse – Power BI Implementation Guide

> **Synthetic Dataset Notice**: All CSV files in `powerbi/data/` originate from the 100% synthetic PayPulse cleaned warehouse (`150,000` transactions, `5,423` refunds, `10,000` customers, `1,000` merchants, `7` payment methods, `365` calendar dates from `2025-12-01` to `2026-11-30`).

---

## 1. Star Schema Data Model Architecture

Load all six CSV files located in `powerbi/data/` via **Home → Get Data → Text/CSV** (or connect directly to PostgreSQL views):

| Table | Role | Row Count | Grain / Primary Key |
|---|---|---:|---|
| `Fact_Transactions` | Primary Fact | 150,000 | 1 row per cleaned transaction (`transaction_id`) |
| `Fact_Refunds` | Secondary Fact | 5,423 | 1 row per refund request (`refund_id`) |
| `Dim_Date` | Conformed Dimension | 365 | 1 row per calendar date (`date_key` / `full_date`) |
| `Dim_Customer` | Conformed Dimension | 10,000 | 1 row per customer (`customer_id`) |
| `Dim_Merchant` | Conformed Dimension | 1,000 | 1 row per merchant (`merchant_id`) |
| `Dim_Payment_Method` | Conformed Dimension | 7 | 1 row per payment rail (`payment_method_id`) |

### Star Schema Relationship Specification

Configure relationships in **Model View** using single-direction filtering from Dimensions to Facts (`1:*`):

```mermaid
erDiagram
    Dim_Date ||--o{ Fact_Transactions : "date_key (Active)"
    Dim_Customer ||--o{ Fact_Transactions : "customer_id (Active)"
    Dim_Merchant ||--o{ Fact_Transactions : "merchant_id (Active)"
    Dim_Payment_Method ||--o{ Fact_Transactions : "payment_method_id (Active)"

    Dim_Date ||--o{ Fact_Refunds : "txn_date_key (Active) / refund_date_key (Inactive)"
    Dim_Customer ||--o{ Fact_Refunds : "customer_id (Active)"
    Dim_Merchant ||--o{ Fact_Refunds : "merchant_id (Active)"
    Dim_Payment_Method ||--o{ Fact_Refunds : "payment_method_id (Active)"
```

> **Important Design Note on `Fact_Refunds` ↔ `Dim_Date`**:
> - Link `Dim_Date[date_key]` → `Fact_Refunds[txn_date_key]` as the **Active** relationship so `Refund Rate` aligns refunded transactions to the same transaction cohort month as `Successful Transaction Count` (ensuring 100% consistency with PostgreSQL monthly cohort math).
> - Optionally create an **Inactive** relationship `Dim_Date[date_key]` → `Fact_Refunds[refund_date_key]` and activate via `USERELATIONSHIP(Dim_Date[date_key], Fact_Refunds[refund_date_key])` when reporting cash-outflow by refund initiation date.
> - Mark `Dim_Date` as the official **Date Table** (`Table Tools → Mark as date table → full_date`) and set `year_month` **Sort by Column** → `year_month_sort`, and `day_name` **Sort by Column** → `day_of_week_num`.

---

## 2. Power Query (M) Preparation Checklist

1. Set explicit column data types on load:
   - `Fact_Transactions[amount]`, `processing_fee_usd`, `Fact_Refunds[refund_amount]` → **Fixed Decimal Number (Currency `$`)**
   - `Dim_Date[full_date]`, `Dim_Customer[signup_date]`, `Dim_Merchant[onboarding_date]` → **Date**
   - `Fact_Transactions[date_key]`, `hour_of_day`, `attempt_count`, `payment_method_id` → **Whole Number**
2. Hide surrogate/join keys on fact tables (`date_key`, `customer_id`, `merchant_id`, `payment_method_id`) from Report View so business authors always filter via Dimension tables.
3. Create a dedicated empty table named `_Measures` (`Home → Enter Data → Name: _Measures`) to organize all DAX measures cleanly into display folders (`01 Core KPIs`, `02 Reliability`, `03 Refunds & Leakage`, `04 Concentration`, `05 Time Intelligence`).

---

## 3. DAX Measures & PostgreSQL Reconciliation Benchmarks

Import all measures from [`powerbi/dax_measures.dax`](./dax_measures.dax). With no report filters applied, your Power BI KPI cards **must reconcile identically** to PostgreSQL `vw_executive_kpis`:

| Power BI DAX Measure | Format String | Verified Benchmark (Full 150k Dataset) | PostgreSQL Equivalent (`vw_executive_kpis`) |
|---|---|---:|---|
| `[Total Transaction Count]` | `#,##0` | **150,000** | `total_transactions` |
| `[Successful Transaction Count]` | `#,##0` | **127,398** | `successful_transactions` |
| `[Failed Transaction Count]` | `#,##0` | **19,036** | `failed_transactions` |
| `[Reversed Transaction Count]` | `#,##0` | **2,876** | `reversed_transactions` |
| `[Total Transaction Value]` | `$#,##0.00` | **$26,288,475.71** | `total_transaction_value` |
| `[Successful Transaction Value]` | `$#,##0.00` | **$22,189,208.06** | `successful_transaction_value` |
| `[Failed Transaction Value]` | `$#,##0.00` | **$3,501,433.74** | `failed_transaction_value` |
| `[Reversed Transaction Value]` | `$#,##0.00` | **$477,559.16** | `reversed_transaction_value` |
| `[Average Transaction Value]` | `$#,##0.00` | **$175.26** | `average_transaction_value` |
| `[Success Rate]` | `0.00%` | **84.93%** | `success_rate_pct` |
| `[Failure Rate]` | `0.00%` | **12.69%** | `failure_rate_pct` |
| `[Reversal Rate]` | `0.00%` | **1.92%** | `reversal_rate_pct` |
| `[Total Refund Value]` | `$#,##0.00` | **$943,076.26** | `total_refund_value` |
| `[Refund Rate]` | `0.00%` | **3.90%** | `refund_rate_pct` |
| `[Unique Customers]` | `#,##0` | **9,737** | `unique_customers` |
| `[Active Merchants]` | `#,##0` | **1,000** | `active_merchants` |

---

## 4. Recommended 5-Page Executive Report Architecture

1. **Page 1 — Executive Payments Overview**
   - Top KPI ribbon (6 Callout Cards): Total TPV, Settled TPV, Success Rate, Failure Rate, Total Refund Value, MoM Transaction Growth.
   - Combo Line & Clustered Column Chart: Monthly TPV (bars) vs Success Rate % (line).
   - Horizontal Bar Chart: Payment Method Failure Rate with conditional color rules (`>15%` coral red, `10–15%` amber, `<10%` emerald).
   - Persistent top slicers: Date Range (`Dim_Date[full_date]`), Payment Method, Merchant Tier, Channel.
2. **Page 2 — Payment Reliability & Failure Diagnostics**
   - Clustered Bar Chart: Failure Reason Pareto (`Fact_Transactions[failure_reason]`) sorted descending by `[Failed Transaction Value]`.
   - Matrix Heatmap: Hour of Day (`0–23`) × Payment Method displaying `[Failure Rate]` with background color scale highlighting `01:00–03:59` maintenance & `19:00–22:59` rush windows.
   - Daily Trend Line with `[Rolling 7-Day Failure Rate]` spotlighting the Sept 14–15 ApexGate incident.
3. **Page 3 — Merchant Concentration & SDK Risk**
   - Top-20 Merchant Table with `[Total Transaction Value]`, `[Merchant Contribution Percentage]`, `[Failure Rate]`, and `Dim_Merchant[gateway_version]`.
   - Scatter Plot: X = `[Total Transaction Count]`, Y = `[Failure Rate]`, Bubble Size = `[Failed Transaction Value]`, Color = `gateway_version` (immediately isolates high-volume `v1.9 Legacy` remediation targets!).
4. **Page 4 — Customer Segments & Channel Mix**
   - Stacked Bar Chart: `[Total Transaction Value]` by `Dim_Customer[customer_segment]` split by `Dim_Payment_Method[method_name]`.
   - Regional Map / Filled Bar: `[Total Transaction Value]` & `[Unique Customers]` by `Dim_Customer[region]`.
5. **Page 5 — Refunds, Reversals & Financial Leakage**
   - Waterfall Chart: Attempted TPV → Failed Value → Reversed Value → Processed Refunds → Net Retained Value.
   - Matrix: `Dim_Merchant[merchant_category]` × `[Refund Rate]`, `[Refund Value Rate]`, and Avg Turnaround Hours (`AVERAGE(Fact_Refunds[turnaround_hours])`).

---

## 5. Governance & Performance Best Practices

- Enable **Query Reduction** slicers with an Apply button if connecting DirectQuery to PostgreSQL.
- For Import mode on the 150k dataset, `.pbix` memory footprint stays under **18 MB** with sub-100ms cross-filtering.
- Include a visible footer text box on every report page noting: *"Synthetic Dataset — Statistical anomalies indicate unusual activity for review, not confirmed fraud."*

# PayPulse – Senior Fintech SQL Interview Pack (15 Analytical Challenges)

> **Companion SQL File**: [`sql/04_sql_interview_pack.sql`](../sql/04_sql_interview_pack.sql)  
> **Execution Status**: All 15 queries verified live against **PostgreSQL 16.11** on the 150,000-row PayPulse relational warehouse (`total execution time < 1.3s`).

---

## IQ01 — Gaps & Islands: Longest Consecutive Failure Streak per Customer
- **Business Question**: Which customers experienced the longest uninterrupted run of consecutive `FAILED` transactions, how long did each streak last, and how much attempted value was affected?
- **SQL Concepts Tested**: Dual `ROW_NUMBER()` difference technique (classic Gaps & Islands), `PARTITION BY`, composite deterministic ordering (`transaction_timestamp, transaction_id`), interval arithmetic (`EXTRACT(EPOCH ...)`).
- **Analytical Logic**: Subtracting `ROW_NUMBER() OVER (PARTITION BY customer_id, status ORDER BY ...)` from `ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY ...)` produces a constant `island_grp` identifier for contiguous identical-status blocks. Grouping by `(customer_id, island_grp)` where `status = 'FAILED'` isolates exact failure streaks without recursive CTE overhead.
- **Edge Cases & Performance**: Always include `transaction_id` as a tie-breaker in `ORDER BY` to keep grouping deterministic when two transactions share the exact same second. Supported by composite index `idx_txn_customer_ts`.

---

## IQ02 — Minimum Merchants Driving 50% of Platform Settled Value (Pareto Threshold)
- **Business Question**: What is the exact minimum count of top merchants required to cross 50% of total settled (`SUCCESS`) transaction value?
- **SQL Concepts Tested**: Running cumulative totals (`SUM() OVER (ROWS UNBOUNDED PRECEDING)`), `LAG(..., 1, 0)` boundary inclusion, Pareto/concentration modeling.
- **Analytical Logic**: Filtering `WHERE cum_tpv <= total_tpv * 0.50` is a classic interview trap — it **omits** the exact merchant that crosses the 50% mark! Instead, use `LAG(cum_tpv, 1, 0)` and filter `WHERE prev_cum_tpv < total_tpv * 0.50` so the threshold-crossing merchant is accurately included.
- **Edge Cases**: Exclude `FAILED`, `REVERSED`, and `PENDING` rows so Pareto concentration reflects real settled revenue exposure.

---

## IQ03 — Customer Post-Failure Recovery Behavior Within 30 Minutes
- **Business Question**: When a customer's payment fails, what percentage retry and succeed within 30 minutes, and how many switch payment methods to complete checkout?
- **SQL Concepts Tested**: Multi-column `LEAD()` window functions (`next_status`, `next_ts`, `next_pm_id`), `INTERVAL '30 minutes'` timestamp comparison, conditional `COUNT(*) FILTER (WHERE ...)`.
- **Analytical Logic**: Computing `LEAD()` across **all** customer transactions (before filtering `WHERE status = 'FAILED'`) preserves the true chronological next attempt. Filtering in the inner CTE would corrupt the sequence!
- **Operational Relevance**: Directly informs whether checkout UI should automatically prompt a fallback payment rail (e.g., Instant Rail / Digital Wallet) after a Net Banking decline.

---

## IQ04 — Month-over-Month Merchant Churn & Reactivation Classification
- **Business Question**: In each calendar month, how many active merchants are Newly Active, Retained (active prior month), or Reactivated (returning after a 1+ month gap)?
- **SQL Concepts Tested**: `DATE_TRUNC('month', ...)`, `DISTINCT` monthly spine, `LAG(active_month)` + `MIN(active_month) OVER (PARTITION BY merchant_id)`, PostgreSQL date-interval arithmetic.
- **Analytical Logic**: Deduplicating to one row per `(merchant_id, active_month)` first ensures `LAG()` measures month-level cadence cleanly. Comparing `prev_month = (active_month - INTERVAL '1 month')::DATE` separates uninterrupted retention from lapsed reactivations cleanly across month boundaries (including leap years and 30/31-day months).

---

## IQ05 — Rolling 7-Day vs. Prior 7-Day Gateway Failure Spike Detector
- **Business Question**: Which gateway providers suffered sudden week-over-week reliability deterioration (>= +3.0 percentage points vs. the immediately preceding 7 days)?
- **SQL Concepts Tested**: Dual sliding window frames (`ROWS BETWEEN 6 PRECEDING AND CURRENT ROW` vs `ROWS BETWEEN 13 PRECEDING AND 7 PRECEDING`), partitioned time-series monitoring.
- **Analytical Logic**: Comparing contiguous non-overlapping 7-day windows smooths day-of-week noise while immediately surfacing upstream incidents such as PayPulse's **Sept 14–15, 2026 ApexGate degradation**.
- **Edge Cases**: Require `prev_7d_avg IS NOT NULL` (or confirm full day spine) so startup warm-up rows don't generate noisy alerts.

---

## IQ06 — Payment Method Cannibalization & Multi-Rail Customer Stickiness
- **Business Question**: Do customers who adopt multiple payment rails transact more frequently and generate higher annual spend than single-rail customers?
- **SQL Concepts Tested**: Two-stage aggregation (`COUNT(DISTINCT payment_method_id)` per customer → grouped distribution), window share calculation `SUM(COUNT(*)) OVER ()`.
- **Analytical Caveat**: Higher spend among multi-rail users reflects **observational correlation** (heavier shoppers naturally encounter more checkout contexts), not proof that adding rails causes higher spending without a controlled experiment.

---

## IQ07 — Value-Weighted vs. Count-Weighted Failure Rate Disparity
- **Business Question**: For each payment rail, does a higher percentage of **dollars** fail than **transaction counts**?
- **SQL Concepts Tested**: Conditional aggregation (`COUNT(*) FILTER` vs `SUM(amount) FILTER`), financial exposure spread calculation.
- **Business Insight**: Whenever `value_failure_rate_pct > count_failure_rate_pct`, larger tickets are failing disproportionately (e.g., issuer daily limits and 3DS step-up friction on `$1,000+` transactions). Standard count-based SLAs mask high-ticket GMV loss!

---

## IQ08 — Merchant Net Dollar Retention (H2 vs. H1 Settled TPV)
- **Business Question**: How much settled TPV did mature merchants active in H1 (`Dec 2025 – May 2026`) retain or expand in H2 (`Jun 2026 – Nov 2026`), segmented by Merchant Tier?
- **SQL Concepts Tested**: Cohort-locked Net Dollar Retention (NDR) math using conditional `SUM() FILTER (WHERE ...)` and denominator locking (`WHERE h1_tpv > 0`).
- **Edge Cases**: Excluding H2-only newly onboarded merchants from the numerator (`FILTER (WHERE h1_tpv > 0)`) is essential — including new merchants inflates NDR artificially!

---

## IQ09 — Gateway Latency Deciles vs. Authorization Approval Rate
- **Business Question**: How steeply does authorization approval rate decay as gateway round-trip latency rises across deciles (D1 fastest → D10 slowest)?
- **SQL Concepts Tested**: `NTILE(10) OVER (ORDER BY gateway_latency_ms)` across `189,102` attempt logs, conditional approval/timeout rate aggregation.
- **Operational Value**: Establishes the empirical millisecond threshold where slow gateway responses transition from elevated wait times into hard `TIMEOUT` failures — guiding optimal timeout and failover thresholds.

---

## IQ10 — Simulated Smart-Routing Uplift (Legacy `v1.9` → Modern `v3.2` SDK)
- **Business Question**: If `v1.9 Legacy` merchants achieved the same success rate observed on `v3.2 Modern` merchants, how much incremental settled TPV and gross MDR could potentially be unlocked?
- **SQL Concepts Tested**: Scalar subqueries referencing aggregated benchmark CTEs, scenario/counterfactual modeling inside SQL.
- **Governance Note**: Clearly framed as a **modeled upper-bound opportunity** based on observed cross-sectional rates, to be validated via phased migration A/B rollout.

---

## IQ11 — Time-to-Refund SLA Compliance (24h / 48h / 72h Bands)
- **Business Question**: Across merchant categories, what are median and P90 refund turnaround hours, and what percentage of processed refunds clear within 24h, 48h, and 72h SLAs?
- **SQL Concepts Tested**: Multi-table joins (`refunds` → `transactions` → `merchants`), exact continuous percentiles (`PERCENTILE_CONT(0.50)` and `PERCENTILE_CONT(0.90)`), `EXTRACT(EPOCH ...)` duration math.
- **Edge Cases**: Filter strictly to `refund_status = 'PROCESSED' AND completed_at IS NOT NULL` so open `PENDING` requests do not skew SLA compliance.

---

## IQ12 — Customer-Relative Personal Spending Outlier Detection
- **Business Question**: Which transactions deviate by `>= 4.5` standard deviations above **that specific customer's own** historical spending mean (requiring >=10 transactions for statistical stability)?
- **SQL Concepts Tested**: Personalized baseline aggregation (`STDDEV_SAMP`, `HAVING COUNT(*) >= 10`), z-score join back to raw transaction facts.
- **Analytical Rigor**: Catches unusual account-level spikes (e.g., a `$1,400` charge on a customer whose personal average is `$28`) that global category thresholds miss — explicitly labeled as a **statistical triage flag, NOT confirmed fraud**.

---

## IQ13 — Conditional Pivot: Failure Reason Mix Shift Across Operating Windows
- **Business Question**: How does the share of each failure reason shift between Daytime (`09–17h`), Evening Rush (`19–22h`), and Overnight Bank Maintenance (`01–03h`)?
- **SQL Concepts Tested**: PostgreSQL conditional pivot via `COUNT(*) FILTER (WHERE EXTRACT(HOUR ...) BETWEEN ...)` combined with window denominators `SUM(COUNT(*) FILTER (...)) OVER ()`.
- **Insight**: Immediately isolates `Bank Server Maintenance` surging during `01–03h` while `Insufficient Funds` and `Issuer Bank Timeout` dominate daytime and evening rush.

---

## IQ14 — End-to-End Multi-Attempt Settlement Efficiency (`BOOL_OR` Aggregation)
- **Business Question**: How do average attempt counts and cumulative gateway wait times differ between transactions that experienced at least one upstream timeout vs. clean single-shot authorizations?
- **SQL Concepts Tested**: PostgreSQL boolean aggregate `BOOL_OR(attempt_status = 'TIMEOUT')`, pre-aggregated CTE join to prevent fan-out double-counting of `transactions.amount`.
- **Interview Trap Avoided**: Joining `transactions` (1 row) directly to `payment_attempts` (1–4 rows) before calling `SUM(t.amount)` double-counts TPV! Pre-aggregating `payment_attempts` to 1 row per `transaction_id` first guarantees exact TPV accuracy.

---

## IQ15 — Herfindahl-Hirschman Index (HHI) of Merchant Concentration by Category
- **Business Question**: Which merchant categories are structurally concentrated (dominated by 1–2 flagship Enterprise accounts) vs. diversified across many merchants?
- **SQL Concepts Tested**: Window partition totals `SUM(SUM(amount)) OVER (PARTITION BY merchant_category)`, `POWER()` market-share squaring, regulatory HHI classification thresholds (`>= 2,500` Highly Concentrated, `1,500–2,499` Moderately Concentrated, `< 1,500` Diversified).
- **Business Value**: Quantifies category-level merchant churn vulnerability for commercial underwriting and reserve risk management.

-- =============================================================================
-- PayPulse: Digital Payments & Transaction Intelligence
-- File: sql/04_sql_interview_pack.sql
-- Purpose: 15 challenging senior fintech SQL interview queries covering gaps &
--          islands, rolling velocity windows, retry attribution, Pareto share,
--          churn/reactivation, dynamic gateway failover simulation, and cohort
--          economics. Companion explanations live in docs/SQL_INTERVIEW_GUIDE.md.
-- =============================================================================

-- @query: IQ01 | Gaps & Islands: Longest Consecutive Failure Streak per Customer
WITH sequenced AS (
    SELECT
        customer_id,
        transaction_id,
        transaction_timestamp,
        status,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY transaction_timestamp, transaction_id)
        - ROW_NUMBER() OVER (PARTITION BY customer_id, status ORDER BY transaction_timestamp, transaction_id) AS island_grp
    FROM transactions
),
failure_islands AS (
    SELECT
        customer_id,
        island_grp,
        COUNT(*)                   AS consecutive_failures,
        MIN(transaction_timestamp) AS streak_start,
        MAX(transaction_timestamp) AS streak_end,
        ROUND(SUM(amount), 2)      AS streak_value_usd
    FROM sequenced s
    JOIN transactions t USING (transaction_id, customer_id, transaction_timestamp, status)
    WHERE status = 'FAILED'
    GROUP BY customer_id, island_grp
)
SELECT
    customer_id,
    consecutive_failures,
    streak_start,
    streak_end,
    ROUND(EXTRACT(EPOCH FROM (streak_end - streak_start)) / 60.0, 1) AS streak_duration_mins,
    streak_value_usd
FROM failure_islands
ORDER BY consecutive_failures DESC, streak_value_usd DESC
LIMIT 15;

-- @query: IQ02 | Minimum Merchants Driving 50% of Platform Settled Value (Pareto Threshold)
WITH merch_settled AS (
    SELECT
        m.merchant_id,
        m.merchant_name,
        m.merchant_tier,
        SUM(t.amount) AS settled_tpv
    FROM transactions t
    JOIN merchants m ON t.merchant_id = m.merchant_id
    WHERE t.status = 'SUCCESS'
    GROUP BY m.merchant_id, m.merchant_name, m.merchant_tier
),
pareto AS (
    SELECT
        *,
        ROW_NUMBER() OVER (ORDER BY settled_tpv DESC)                                        AS rank_num,
        SUM(settled_tpv) OVER (ORDER BY settled_tpv DESC ROWS UNBOUNDED PRECEDING)           AS cum_tpv,
        SUM(settled_tpv) OVER ()                                                             AS total_tpv
    FROM merch_settled
),
with_prev AS (
    SELECT
        *,
        LAG(cum_tpv, 1, 0) OVER (ORDER BY rank_num) AS prev_cum_tpv
    FROM pareto
)
SELECT
    COUNT(*)                                                AS merchants_needed_for_50pct_tpv,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM merch_settled), 2) AS pct_of_merchant_base,
    ROUND(MAX(cum_tpv), 2)                                  AS cumulative_tpv_usd,
    ROUND(100.0 * MAX(cum_tpv) / MAX(total_tpv), 2)         AS exact_share_achieved_pct
FROM with_prev
WHERE prev_cum_tpv < total_tpv * 0.50;

-- @query: IQ03 | Customer Recovery Behavior After a Failed Payment (Did They Retry & Succeed Within 30 Mins?)
WITH next_events AS (
    SELECT
        transaction_id,
        customer_id,
        merchant_id,
        payment_method_id,
        transaction_timestamp,
        amount,
        status,
        LEAD(status)            OVER (PARTITION BY customer_id ORDER BY transaction_timestamp, transaction_id) AS next_status,
        LEAD(transaction_timestamp) OVER (PARTITION BY customer_id ORDER BY transaction_timestamp, transaction_id) AS next_ts,
        LEAD(payment_method_id) OVER (PARTITION BY customer_id ORDER BY transaction_timestamp, transaction_id) AS next_pm_id
    FROM transactions
)
SELECT
    pm.method_name                                                                         AS failed_method,
    COUNT(*)                                                                               AS total_failed_txns,
    COUNT(*) FILTER (
        WHERE next_status = 'SUCCESS'
          AND next_ts <= transaction_timestamp + INTERVAL '30 minutes'
    )                                                                                      AS recovered_within_30m,
    ROUND(100.0 * COUNT(*) FILTER (
        WHERE next_status = 'SUCCESS'
          AND next_ts <= transaction_timestamp + INTERVAL '30 minutes'
    ) / COUNT(*), 2)                                                                       AS customer_recovery_rate_pct,
    COUNT(*) FILTER (
        WHERE ne.next_status = 'SUCCESS'
          AND ne.next_ts <= ne.transaction_timestamp + INTERVAL '30 minutes'
          AND ne.next_pm_id <> ne.payment_method_id
    )                                                                                      AS switched_payment_method_cnt
FROM next_events ne
JOIN payment_methods pm ON ne.payment_method_id = pm.payment_method_id
WHERE ne.status = 'FAILED'
GROUP BY pm.method_name
ORDER BY total_failed_txns DESC;

-- @query: IQ04 | Month-over-Month Merchant Churn & Reactivation Classification
WITH merch_months AS (
    SELECT DISTINCT
        merchant_id,
        DATE_TRUNC('month', transaction_timestamp)::DATE AS active_month
    FROM transactions
    WHERE status = 'SUCCESS'
),
with_lag AS (
    SELECT
        merchant_id,
        active_month,
        LAG(active_month) OVER (PARTITION BY merchant_id ORDER BY active_month) AS prev_month,
        MIN(active_month) OVER (PARTITION BY merchant_id)                       AS first_month
    FROM merch_months
)
SELECT
    TO_CHAR(active_month, 'YYYY-MM') AS year_month,
    COUNT(*) FILTER (WHERE active_month = first_month)                                                  AS new_active_merchants,
    COUNT(*) FILTER (WHERE prev_month = (active_month - INTERVAL '1 month')::DATE)                      AS retained_merchants,
    COUNT(*) FILTER (WHERE prev_month IS NOT NULL AND prev_month < (active_month - INTERVAL '1 month')::DATE) AS reactivated_merchants,
    COUNT(*)                                                                                            AS total_active_merchants
FROM with_lag
GROUP BY active_month
ORDER BY active_month;

-- @query: IQ05 | Rolling 7-Day vs Prior 7-Day Gateway Failure Spike Detector (Self-Window Comparison)
WITH gw_daily AS (
    SELECT
        gateway_provider,
        CAST(transaction_timestamp AS DATE)                                    AS txn_date,
        COUNT(*)                                                               AS txns,
        100.0 * COUNT(*) FILTER (WHERE status = 'FAILED') / COUNT(*)           AS fail_rate
    FROM transactions
    GROUP BY 1, 2
),
rolling AS (
    SELECT
        gateway_provider,
        txn_date,
        txns,
        ROUND(fail_rate, 2) AS daily_fail_rate,
        ROUND(AVG(fail_rate) OVER (
            PARTITION BY gateway_provider ORDER BY txn_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ), 2) AS curr_7d_avg,
        ROUND(AVG(fail_rate) OVER (
            PARTITION BY gateway_provider ORDER BY txn_date ROWS BETWEEN 13 PRECEDING AND 7 PRECEDING
        ), 2) AS prev_7d_avg
    FROM gw_daily
)
SELECT
    gateway_provider,
    txn_date,
    txns,
    daily_fail_rate,
    curr_7d_avg,
    prev_7d_avg,
    ROUND(curr_7d_avg - prev_7d_avg, 2) AS spike_delta_pct_pts
FROM rolling
WHERE prev_7d_avg IS NOT NULL
  AND (curr_7d_avg - prev_7d_avg) >= 3.0
ORDER BY spike_delta_pct_pts DESC
LIMIT 15;

-- @query: IQ06 | Payment Method Cannibalization & Multi-Rail Customer Stickiness
WITH cust_rails AS (
    SELECT
        customer_id,
        COUNT(DISTINCT payment_method_id) AS distinct_rails_used,
        COUNT(*)                          AS total_txns,
        SUM(amount)                       AS total_spend
    FROM transactions
    WHERE status = 'SUCCESS'
    GROUP BY customer_id
)
SELECT
    distinct_rails_used,
    COUNT(*)                                               AS customer_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)     AS pct_of_customers,
    ROUND(AVG(total_txns), 2)                              AS avg_txns_per_customer,
    ROUND(AVG(total_spend), 2)                             AS avg_annual_spend_usd
FROM cust_rails
GROUP BY distinct_rails_used
ORDER BY distinct_rails_used;

-- @query: IQ07 | Value-Weighted vs Count-Weighted Failure Rate Disparity (High-Ticket Risk Exposure)
SELECT
    pm.method_name,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED') / COUNT(*), 2)                 AS count_failure_rate_pct,
    ROUND(100.0 * SUM(t.amount) FILTER (WHERE t.status = 'FAILED') / SUM(t.amount), 2)       AS value_failure_rate_pct,
    ROUND(
        (100.0 * SUM(t.amount) FILTER (WHERE t.status = 'FAILED') / SUM(t.amount))
        - (100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED') / COUNT(*)),
        2
    )                                                                                        AS value_vs_count_spread_pts
FROM transactions t
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
GROUP BY pm.method_name
ORDER BY value_vs_count_spread_pts DESC;

-- @query: IQ08 | Merchant Net Dollar Retention (H2 vs H1 Settled TPV for Mature Merchants)
WITH half_year AS (
    SELECT
        merchant_id,
        SUM(amount) FILTER (WHERE transaction_timestamp <  TIMESTAMP '2026-06-01 00:00:00') AS h1_tpv,
        SUM(amount) FILTER (WHERE transaction_timestamp >= TIMESTAMP '2026-06-01 00:00:00') AS h2_tpv
    FROM transactions
    WHERE status = 'SUCCESS'
    GROUP BY merchant_id
)
SELECT
    m.merchant_tier,
    COUNT(*) FILTER (WHERE h1_tpv > 0)                                     AS h1_active_merchants,
    ROUND(SUM(h1_tpv), 2)                                                  AS total_h1_tpv_usd,
    ROUND(SUM(h2_tpv) FILTER (WHERE h1_tpv > 0), 2)                        AS total_h2_retained_tpv_usd,
    ROUND(100.0 * SUM(h2_tpv) FILTER (WHERE h1_tpv > 0) / NULLIF(SUM(h1_tpv), 0), 2) AS net_dollar_retention_pct
FROM half_year hy
JOIN merchants m ON hy.merchant_id = m.merchant_id
GROUP BY m.merchant_tier
ORDER BY net_dollar_retention_pct DESC;

-- @query: IQ09 | Gateway Latency Deciles vs Authorization Approval Rate
WITH attempt_deciles AS (
    SELECT
        gateway_latency_ms,
        attempt_status,
        NTILE(10) OVER (ORDER BY gateway_latency_ms) AS latency_decile
    FROM payment_attempts
)
SELECT
    latency_decile,
    MIN(gateway_latency_ms)                                                        AS min_ms,
    MAX(gateway_latency_ms)                                                        AS max_ms,
    COUNT(*)                                                                       AS attempt_count,
    ROUND(100.0 * COUNT(*) FILTER (WHERE attempt_status = 'APPROVED') / COUNT(*), 2) AS approval_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE attempt_status = 'TIMEOUT')  / COUNT(*), 2) AS timeout_rate_pct
FROM attempt_deciles
GROUP BY latency_decile
ORDER BY latency_decile;

-- @query: IQ10 | Simulated Smart-Routing Uplift (Migrating v1.9 Legacy Merchants to v3.2 Modern Baseline)
WITH version_rates AS (
    SELECT
        m.gateway_version,
        1.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS') / COUNT(*) AS sr
    FROM transactions t
    JOIN merchants m ON t.merchant_id = m.merchant_id
    GROUP BY m.gateway_version
),
legacy_exposure AS (
    SELECT
        m.merchant_tier,
        COUNT(t.transaction_id) AS legacy_txns,
        SUM(t.amount)           AS legacy_attempted_tpv,
        SUM(t.amount) FILTER (WHERE t.status = 'SUCCESS') AS legacy_actual_settled_tpv,
        AVG(m.mdr_rate_pct)     AS avg_mdr_pct
    FROM transactions t
    JOIN merchants m ON t.merchant_id = m.merchant_id
    WHERE m.gateway_version = 'v1.9 Legacy'
    GROUP BY m.merchant_tier
)
SELECT
    le.merchant_tier,
    le.legacy_txns,
    ROUND(le.legacy_attempted_tpv, 2)                                                          AS legacy_attempted_tpv_usd,
    ROUND(le.legacy_actual_settled_tpv, 2)                                                     AS actual_settled_tpv_usd,
    ROUND(le.legacy_attempted_tpv * (SELECT sr FROM version_rates WHERE gateway_version = 'v3.2 Modern'), 2) AS simulated_v32_settled_tpv_usd,
    ROUND(
        (le.legacy_attempted_tpv * (SELECT sr FROM version_rates WHERE gateway_version = 'v3.2 Modern'))
        - le.legacy_actual_settled_tpv,
        2
    )                                                                                          AS incremental_recoverable_tpv_usd,
    ROUND(
        ((le.legacy_attempted_tpv * (SELECT sr FROM version_rates WHERE gateway_version = 'v3.2 Modern'))
        - le.legacy_actual_settled_tpv) * (le.avg_mdr_pct / 100.0),
        2
    )                                                                                          AS est_incremental_mdr_usd
FROM legacy_exposure le
ORDER BY incremental_recoverable_tpv_usd DESC;

-- @query: IQ11 | Time-to-Refund SLA Compliance (Share of Refunds Completed Within 24h / 48h / 72h)
WITH durations AS (
    SELECT
        m.merchant_category,
        EXTRACT(EPOCH FROM (r.completed_at - r.initiated_at)) / 3600.0 AS hours_to_complete
    FROM refunds r
    JOIN transactions t ON r.transaction_id = t.transaction_id
    JOIN merchants m    ON t.merchant_id = m.merchant_id
    WHERE r.refund_status = 'PROCESSED'
      AND r.completed_at IS NOT NULL
)
SELECT
    merchant_category,
    COUNT(*)                                                                             AS processed_refunds,
    ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY hours_to_complete)::NUMERIC, 1)   AS median_hours,
    ROUND(PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY hours_to_complete)::NUMERIC, 1)   AS p90_hours,
    ROUND(100.0 * COUNT(*) FILTER (WHERE hours_to_complete <= 24) / COUNT(*), 1)         AS within_24h_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE hours_to_complete <= 48) / COUNT(*), 1)         AS within_48h_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE hours_to_complete <= 72) / COUNT(*), 1)         AS within_72h_pct
FROM durations
GROUP BY merchant_category
ORDER BY median_hours DESC;

-- @query: IQ12 | Customer-Relative Spending Outlier Detection (Personal Z-Score vs Own History)
-- NOTE: Statistical personal baseline anomaly — NOT confirmed fraud.
WITH cust_baseline AS (
    SELECT
        customer_id,
        COUNT(*)            AS cust_txns,
        AVG(amount)         AS cust_mean,
        STDDEV_SAMP(amount) AS cust_std
    FROM transactions
    GROUP BY customer_id
    HAVING COUNT(*) >= 10 AND STDDEV_SAMP(amount) > 0
)
SELECT
    t.transaction_id,
    t.customer_id,
    t.transaction_timestamp,
    t.amount,
    ROUND(cb.cust_mean::NUMERIC, 2)                                       AS customer_hist_mean_usd,
    ROUND(cb.cust_std::NUMERIC, 2)                                        AS customer_hist_std_usd,
    ROUND(((t.amount - cb.cust_mean) / cb.cust_std)::NUMERIC, 2)          AS personal_z_score,
    t.status
FROM transactions t
JOIN cust_baseline cb ON t.customer_id = cb.customer_id
WHERE ((t.amount - cb.cust_mean) / cb.cust_std) >= 4.5
ORDER BY personal_z_score DESC
LIMIT 20;

-- @query: IQ13 | Top Failure Reason Shift During Peak Evening Hours vs Daytime (Conditional Pivot)
SELECT
    failure_reason,
    COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 9 AND 17)  AS daytime_fails,
    COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 19 AND 22) AS evening_fails,
    COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 1 AND 3)   AS maintenance_fails,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 1 AND 3)
        / NULLIF(SUM(COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 1 AND 3)) OVER (), 0),
        2
    )                                                                                   AS maint_share_pct,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 19 AND 22)
        / NULLIF(SUM(COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 19 AND 22)) OVER (), 0),
        2
    )                                                                                   AS evening_share_pct
FROM transactions
WHERE status = 'FAILED'
GROUP BY failure_reason
ORDER BY maint_share_pct DESC;

-- @query: IQ14 | End-to-End Settlement Efficiency: Transactions Reaching Final Status via Multi-Attempt Path
WITH attempt_agg AS (
    SELECT
        transaction_id,
        COUNT(*)                     AS logged_attempts,
        SUM(gateway_latency_ms)      AS cumulative_latency_ms,
        BOOL_OR(attempt_status = 'TIMEOUT') AS experienced_timeout
    FROM payment_attempts
    GROUP BY transaction_id
)
SELECT
    t.status,
    a.experienced_timeout,
    COUNT(*)                                   AS txn_count,
    ROUND(AVG(a.logged_attempts), 2)           AS avg_attempts,
    ROUND(AVG(a.cumulative_latency_ms), 1)     AS avg_total_latency_ms,
    ROUND(SUM(t.amount), 2)                    AS total_value_usd
FROM transactions t
JOIN attempt_agg a ON t.transaction_id = a.transaction_id
GROUP BY t.status, a.experienced_timeout
ORDER BY t.status, a.experienced_timeout;

-- @query: IQ15 | Herfindahl-Hirschman Index (HHI) of Merchant Concentration by Category
WITH cat_merch AS (
    SELECT
        m.merchant_category,
        m.merchant_id,
        SUM(t.amount) AS merch_tpv,
        SUM(SUM(t.amount)) OVER (PARTITION BY m.merchant_category) AS cat_tpv
    FROM transactions t
    JOIN merchants m ON t.merchant_id = m.merchant_id
    WHERE t.status = 'SUCCESS'
    GROUP BY m.merchant_category, m.merchant_id
)
SELECT
    merchant_category,
    COUNT(*)                                                                 AS active_merchants,
    ROUND(MAX(cat_tpv), 2)                                                   AS category_settled_tpv_usd,
    ROUND(MAX(100.0 * merch_tpv / cat_tpv), 2)                               AS top_merchant_share_pct,
    ROUND(SUM(POWER(100.0 * merch_tpv / cat_tpv, 2))::NUMERIC, 1)            AS hhi_index,
    CASE
        WHEN SUM(POWER(100.0 * merch_tpv / cat_tpv, 2)) >= 2500 THEN 'Highly Concentrated'
        WHEN SUM(POWER(100.0 * merch_tpv / cat_tpv, 2)) >= 1500 THEN 'Moderately Concentrated'
        ELSE 'Competitive / Diversified'
    END                                                                      AS concentration_level
FROM cat_merch
GROUP BY merchant_category
ORDER BY hhi_index DESC;

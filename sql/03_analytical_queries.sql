-- =============================================================================
-- PayPulse: Digital Payments & Transaction Intelligence
-- File: sql/03_analytical_queries.sql
-- Purpose: 42 production-grade PostgreSQL analytical queries spanning executive
--          KPIs, payment rails, failures, merchant concentration, customer
--          behaviour, refunds/reversals, time-series, and statistical anomalies.
-- Note:    All anomaly queries identify UNUSUAL PATTERNS for triage, NOT
--          confirmed fraud cases. Dataset is 100% synthetic.
-- =============================================================================

-- @query: Q01 | Executive Platform KPI Summary (Volume, Value, Rates)
WITH txn_metrics AS (
    SELECT
        COUNT(*)                                                  AS total_transactions,
        COUNT(*) FILTER (WHERE status = 'SUCCESS')                AS successful_transactions,
        COUNT(*) FILTER (WHERE status = 'FAILED')                 AS failed_transactions,
        COUNT(*) FILTER (WHERE status = 'REVERSED')               AS reversed_transactions,
        COUNT(*) FILTER (WHERE status = 'PENDING')                AS pending_transactions,
        ROUND(SUM(amount), 2)                                     AS total_transaction_value,
        ROUND(SUM(amount) FILTER (WHERE status = 'SUCCESS'), 2)   AS settled_transaction_value,
        ROUND(SUM(amount) FILTER (WHERE status = 'FAILED'), 2)    AS failed_transaction_value,
        ROUND(SUM(amount) FILTER (WHERE status = 'REVERSED'), 2)  AS reversed_transaction_value,
        ROUND(AVG(amount), 2)                                     AS avg_transaction_value,
        ROUND(PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY amount)::NUMERIC, 2) AS median_transaction_value,
        ROUND(SUM(processing_fee_usd), 2)                         AS total_processing_fees,
        COUNT(DISTINCT customer_id)                               AS unique_customers,
        COUNT(DISTINCT merchant_id)                               AS active_merchants
    FROM transactions
),
refund_metrics AS (
    SELECT
        COUNT(*) FILTER (WHERE refund_status = 'PROCESSED')       AS processed_refunds,
        ROUND(COALESCE(SUM(refund_amount) FILTER (WHERE refund_status = 'PROCESSED'), 0), 2) AS total_refund_value
    FROM refunds
)
SELECT
    t.total_transactions,
    t.successful_transactions,
    t.failed_transactions,
    t.reversed_transactions,
    t.pending_transactions,
    ROUND(100.0 * t.successful_transactions / t.total_transactions, 2) AS success_rate_pct,
    ROUND(100.0 * t.failed_transactions / t.total_transactions, 2)     AS failure_rate_pct,
    ROUND(100.0 * t.reversed_transactions / t.total_transactions, 2)   AS reversal_rate_pct,
    t.total_transaction_value,
    t.settled_transaction_value,
    t.failed_transaction_value,
    t.reversed_transaction_value,
    t.avg_transaction_value,
    t.median_transaction_value,
    t.total_processing_fees,
    r.processed_refunds,
    r.total_refund_value,
    ROUND(100.0 * r.processed_refunds / NULLIF(t.successful_transactions, 0), 2) AS refund_rate_pct,
    t.unique_customers,
    t.active_merchants
FROM txn_metrics t
CROSS JOIN refund_metrics r;

-- @query: Q02 | Transaction Status Breakdown with Share of Volume and Value
SELECT
    status,
    COUNT(*)                                                              AS txn_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)                    AS volume_share_pct,
    ROUND(SUM(amount), 2)                                                 AS total_value_usd,
    ROUND(100.0 * SUM(amount) / SUM(SUM(amount)) OVER (), 2)              AS value_share_pct,
    ROUND(AVG(amount), 2)                                                 AS avg_ticket_usd,
    ROUND(AVG(attempt_count), 2)                                          AS avg_attempts,
    CASE
        WHEN status = 'SUCCESS'  THEN 'Settled Revenue'
        WHEN status = 'FAILED'   THEN 'Lost / Declined Volume'
        WHEN status = 'REVERSED' THEN 'Operational Leakage'
        ELSE 'In-Flight Settlement'
    END                                                                   AS financial_classification
FROM transactions
GROUP BY status
ORDER BY txn_count DESC;

-- @query: Q03 | Comprehensive Financial Impact of Failed, Reversed, and Refunded Transactions
WITH base AS (
    SELECT
        t.status,
        t.amount,
        m.mdr_rate_pct,
        t.amount * (m.mdr_rate_pct / 100.0) AS estimated_mdr_usd
    FROM transactions t
    JOIN merchants m ON t.merchant_id = m.merchant_id
),
rf AS (
    SELECT
        COUNT(*) FILTER (WHERE refund_status = 'PROCESSED')                                AS refund_cnt,
        COALESCE(SUM(refund_amount) FILTER (WHERE refund_status = 'PROCESSED'), 0)         AS refund_val
    FROM refunds
)
SELECT
    ROUND(SUM(amount) FILTER (WHERE status = 'FAILED'), 2)                                 AS failed_volume_usd,
    ROUND(SUM(estimated_mdr_usd) FILTER (WHERE status = 'FAILED'), 2)                      AS est_lost_mdr_from_failures_usd,
    ROUND(SUM(amount) FILTER (WHERE status = 'REVERSED'), 2)                               AS reversed_volume_usd,
    ROUND(SUM(estimated_mdr_usd) FILTER (WHERE status = 'REVERSED'), 2)                    AS est_lost_mdr_from_reversals_usd,
    ROUND(SUM(amount) FILTER (WHERE status IN ('FAILED', 'REVERSED')), 2)                  AS combined_at_risk_volume_usd,
    ROUND(rf.refund_val, 2)                                                                AS processed_refund_volume_usd,
    ROUND(SUM(amount) FILTER (WHERE status IN ('FAILED', 'REVERSED')) + rf.refund_val, 2)  AS total_gross_leakage_usd
FROM base
CROSS JOIN rf
GROUP BY rf.refund_val;

-- @query: Q04 | Payment Method Performance Scorecard (Success, Failure, Reversal, ATV)
SELECT
    pm.method_name,
    pm.rail_category,
    COUNT(t.transaction_id)                                                                AS total_txns,
    ROUND(100.0 * COUNT(t.transaction_id) / SUM(COUNT(t.transaction_id)) OVER (), 2)       AS volume_share_pct,
    ROUND(SUM(t.amount), 2)                                                                AS total_value_usd,
    ROUND(AVG(t.amount), 2)                                                                AS avg_ticket_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS')  / COUNT(*), 2)             AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED')   / COUNT(*), 2)             AS failure_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'REVERSED') / COUNT(*), 2)             AS reversal_rate_pct,
    ROUND(SUM(t.amount) FILTER (WHERE t.status = 'FAILED'), 2)                             AS failed_value_usd,
    ROUND(SUM(t.processing_fee_usd), 2)                                                    AS fee_revenue_usd
FROM transactions t
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
GROUP BY pm.method_name, pm.rail_category
ORDER BY failure_rate_pct DESC;

-- @query: Q05 | Payment Method Latency and Retry Recovery Analysis (Multi-Table Join)
WITH attempt_stats AS (
    SELECT
        t.payment_method_id,
        COUNT(pa.attempt_id)                                                   AS total_attempts,
        ROUND(AVG(pa.gateway_latency_ms), 1)                                   AS avg_latency_ms,
        ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY pa.gateway_latency_ms)::NUMERIC, 1) AS p95_latency_ms,
        COUNT(*) FILTER (WHERE pa.attempt_status = 'TIMEOUT')                  AS timeout_attempts
    FROM payment_attempts pa
    JOIN transactions t ON pa.transaction_id = t.transaction_id
    GROUP BY t.payment_method_id
),
recovery AS (
    SELECT
        payment_method_id,
        COUNT(*) FILTER (WHERE attempt_count > 1)                              AS retried_txns,
        COUNT(*) FILTER (WHERE attempt_count > 1 AND status = 'SUCCESS')       AS recovered_via_retry
    FROM transactions
    GROUP BY payment_method_id
)
SELECT
    pm.method_name,
    a.total_attempts,
    a.avg_latency_ms,
    a.p95_latency_ms,
    a.timeout_attempts,
    r.retried_txns,
    r.recovered_via_retry,
    ROUND(100.0 * r.recovered_via_retry / NULLIF(r.retried_txns, 0), 2)        AS retry_recovery_rate_pct
FROM payment_methods pm
JOIN attempt_stats a ON pm.payment_method_id = a.payment_method_id
JOIN recovery r      ON pm.payment_method_id = r.payment_method_id
ORDER BY a.avg_latency_ms DESC;

-- @query: Q06 | Channel and Device Performance Comparison
SELECT
    channel,
    device_type,
    COUNT(*)                                                                   AS txn_count,
    ROUND(SUM(amount), 2)                                                      AS total_value_usd,
    ROUND(AVG(amount), 2)                                                      AS avg_ticket_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'SUCCESS') / COUNT(*), 2)    AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')  / COUNT(*), 2)    AS failure_rate_pct
FROM transactions
GROUP BY channel, device_type
ORDER BY total_value_usd DESC;

-- @query: Q07 | Gateway Provider Reliability & Latency Benchmark
SELECT
    t.gateway_provider,
    COUNT(DISTINCT t.transaction_id)                                           AS txn_count,
    ROUND(SUM(t.amount), 2)                                                    AS attempted_value_usd,
    ROUND(100.0 * COUNT(DISTINCT t.transaction_id) FILTER (WHERE t.status = 'SUCCESS')
          / COUNT(DISTINCT t.transaction_id), 2)                               AS success_rate_pct,
    ROUND(100.0 * COUNT(DISTINCT t.transaction_id) FILTER (WHERE t.status = 'FAILED')
          / COUNT(DISTINCT t.transaction_id), 2)                               AS failure_rate_pct,
    ROUND(AVG(pa.gateway_latency_ms), 1)                                       AS avg_attempt_latency_ms,
    ROUND(100.0 * COUNT(pa.attempt_id) FILTER (WHERE pa.http_status_code >= 500)
          / COUNT(pa.attempt_id), 2)                                           AS server_5xx_rate_pct
FROM transactions t
JOIN payment_attempts pa ON t.transaction_id = pa.transaction_id
GROUP BY t.gateway_provider
ORDER BY failure_rate_pct DESC;

-- @query: Q08 | Failure Reason Distribution with Cumulative Pareto Share
WITH reason_stats AS (
    SELECT
        failure_reason,
        COUNT(*)              AS failed_count,
        ROUND(SUM(amount), 2) AS failed_value_usd,
        ROUND(AVG(amount), 2) AS avg_failed_ticket_usd
    FROM transactions
    WHERE status = 'FAILED'
    GROUP BY failure_reason
)
SELECT
    failure_reason,
    failed_count,
    ROUND(100.0 * failed_count / SUM(failed_count) OVER (), 2)                                       AS pct_of_failures,
    ROUND(100.0 * SUM(failed_count) OVER (ORDER BY failed_count DESC ROWS UNBOUNDED PRECEDING)
          / SUM(failed_count) OVER (), 2)                                                            AS cumulative_failure_pct,
    failed_value_usd,
    avg_failed_ticket_usd,
    CASE
        WHEN failure_reason IN ('Issuer Bank Timeout', 'Gateway Network Error', 'Bank Server Maintenance')
            THEN 'Technical / Infrastructure'
        WHEN failure_reason IN ('Authentication / 3DS Failed', 'Card Expired / Invalid CVV')
            THEN 'Customer / Auth Friction'
        ELSE 'Customer Balance / Risk Limit'
    END AS root_cause_bucket
FROM reason_stats
ORDER BY failed_count DESC;

-- @query: Q09 | Payment Method x Top Failure Reason Matrix
WITH ranked_reasons AS (
    SELECT
        pm.method_name,
        t.failure_reason,
        COUNT(*)              AS fail_cnt,
        ROUND(SUM(t.amount), 2) AS fail_val,
        ROW_NUMBER() OVER (PARTITION BY pm.method_name ORDER BY COUNT(*) DESC) AS rn,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY pm.method_name), 2) AS share_within_method_pct
    FROM transactions t
    JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
    WHERE t.status = 'FAILED'
    GROUP BY pm.method_name, t.failure_reason
)
SELECT
    method_name,
    failure_reason AS top_failure_reason,
    fail_cnt,
    share_within_method_pct,
    fail_val
FROM ranked_reasons
WHERE rn <= 3
ORDER BY method_name, rn;

-- @query: Q10 | Top 20 Merchants by Total Transaction Value
SELECT
    m.merchant_id,
    m.merchant_name,
    m.merchant_category,
    m.merchant_tier,
    m.gateway_version,
    COUNT(t.transaction_id)                                                    AS total_txns,
    ROUND(SUM(t.amount), 2)                                                    AS total_value_usd,
    ROUND(SUM(t.amount) FILTER (WHERE t.status = 'SUCCESS'), 2)                AS settled_value_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS') / COUNT(*), 2)  AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED')  / COUNT(*), 2)  AS failure_rate_pct,
    ROUND(100.0 * SUM(t.amount) / SUM(SUM(t.amount)) OVER (), 3)               AS platform_value_share_pct
FROM transactions t
JOIN merchants m ON t.merchant_id = m.merchant_id
GROUP BY m.merchant_id, m.merchant_name, m.merchant_category, m.merchant_tier, m.gateway_version
ORDER BY total_value_usd DESC
LIMIT 20;

-- @query: Q11 | Top 3 Merchants per Category Using RANK, DENSE_RANK, and ROW_NUMBER
WITH merch_cat_agg AS (
    SELECT
        m.merchant_category,
        m.merchant_id,
        m.merchant_name,
        COUNT(t.transaction_id)                                 AS txn_count,
        ROUND(SUM(t.amount), 2)                                 AS total_value_usd,
        ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS') / COUNT(*), 2) AS success_rate_pct
    FROM transactions t
    JOIN merchants m ON t.merchant_id = m.merchant_id
    GROUP BY m.merchant_category, m.merchant_id, m.merchant_name
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY merchant_category ORDER BY total_value_usd DESC) AS rn,
        RANK()       OVER (PARTITION BY merchant_category ORDER BY total_value_usd DESC) AS rnk,
        DENSE_RANK() OVER (PARTITION BY merchant_category ORDER BY total_value_usd DESC) AS drnk
    FROM merch_cat_agg
)
SELECT
    merchant_category,
    rn AS category_rank,
    merchant_id,
    merchant_name,
    txn_count,
    total_value_usd,
    success_rate_pct
FROM ranked
WHERE rn <= 3
ORDER BY merchant_category, rn;

-- @query: Q12 | Merchant Concentration Pareto Curve (Top 1%, 5%, 10%, 20% Buckets)
WITH merch_val AS (
    SELECT
        merchant_id,
        SUM(amount) AS merch_tpv,
        COUNT(*)    AS merch_txns
    FROM transactions
    GROUP BY merchant_id
),
ordered AS (
    SELECT
        merchant_id,
        merch_tpv,
        merch_txns,
        ROW_NUMBER() OVER (ORDER BY merch_tpv DESC)                                        AS rank_num,
        COUNT(*)     OVER ()                                                               AS total_merchants,
        SUM(merch_tpv) OVER (ORDER BY merch_tpv DESC ROWS UNBOUNDED PRECEDING)             AS running_tpv,
        SUM(merch_tpv) OVER ()                                                             AS platform_tpv
    FROM merch_val
)
SELECT
    CASE
        WHEN rank_num <= total_merchants * 0.01 THEN 'Top 1% Merchants (1-10)'
        WHEN rank_num <= total_merchants * 0.05 THEN 'Top 1-5% Merchants (11-50)'
        WHEN rank_num <= total_merchants * 0.10 THEN 'Top 5-10% Merchants (51-100)'
        WHEN rank_num <= total_merchants * 0.20 THEN 'Top 10-20% Merchants (101-200)'
        ELSE 'Bottom 80% Merchants (201-1000)'
    END                                                                                    AS concentration_tier,
    COUNT(*)                                                                               AS merchant_count,
    ROUND(SUM(merch_tpv), 2)                                                               AS bucket_value_usd,
    ROUND(100.0 * SUM(merch_tpv) / MAX(platform_tpv), 2)                                   AS bucket_value_share_pct,
    ROUND(100.0 * MAX(running_tpv) / MAX(platform_tpv), 2)                                 AS cumulative_value_share_pct
FROM ordered
GROUP BY 1
ORDER BY MIN(rank_num);

-- @query: Q13 | High-Failure Merchants Requiring Technical Remediation (Correlated / Threshold Subquery)
WITH platform_avg AS (
    SELECT
        100.0 * COUNT(*) FILTER (WHERE status = 'FAILED') / COUNT(*) AS avg_fail_rate
    FROM transactions
)
SELECT
    m.merchant_id,
    m.merchant_name,
    m.merchant_category,
    m.merchant_tier,
    m.gateway_version,
    COUNT(t.transaction_id)                                                    AS total_txns,
    COUNT(*) FILTER (WHERE t.status = 'FAILED')                                AS failed_txns,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED') / COUNT(*), 2)   AS failure_rate_pct,
    ROUND(SUM(t.amount) FILTER (WHERE t.status = 'FAILED'), 2)                 AS failed_value_usd,
    ROUND((100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED') / COUNT(*)) - p.avg_fail_rate, 2) AS bps_above_avg_pct
FROM transactions t
JOIN merchants m ON t.merchant_id = m.merchant_id
CROSS JOIN platform_avg p
GROUP BY m.merchant_id, m.merchant_name, m.merchant_category, m.merchant_tier, m.gateway_version, p.avg_fail_rate
HAVING COUNT(t.transaction_id) >= 100
   AND (100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED') / COUNT(*)) > p.avg_fail_rate * 1.6
ORDER BY failure_rate_pct DESC, failed_value_usd DESC
LIMIT 25;

-- @query: Q14 | Merchant Category Performance & Gateway Version Failure Impact
SELECT
    m.merchant_category,
    COUNT(DISTINCT m.merchant_id)                                              AS active_merchants,
    COUNT(t.transaction_id)                                                    AS total_txns,
    ROUND(SUM(t.amount), 2)                                                    AS total_value_usd,
    ROUND(AVG(t.amount), 2)                                                    AS avg_ticket_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS') / COUNT(*), 2)  AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED')  / COUNT(*), 2)  AS failure_rate_pct,
    DENSE_RANK() OVER (ORDER BY SUM(t.amount) DESC)                            AS value_rank
FROM transactions t
JOIN merchants m ON t.merchant_id = m.merchant_id
GROUP BY m.merchant_category
ORDER BY total_value_usd DESC;

-- @query: Q15 | Hourly Transaction Volume, Value, and Failure Rate Profile (0-23h)
SELECT
    EXTRACT(HOUR FROM transaction_timestamp)::INT                              AS hour_of_day,
    COUNT(*)                                                                   AS txn_count,
    ROUND(SUM(amount), 2)                                                      AS total_value_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'SUCCESS')  / COUNT(*), 2)   AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')   / COUNT(*), 2)   AS failure_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'REVERSED') / COUNT(*), 2)   AS reversal_rate_pct,
    ROUND(SUM(amount) FILTER (WHERE status = 'FAILED'), 2)                     AS failed_value_usd,
    CASE
        WHEN EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 1 AND 3   THEN 'Overnight Bank Maintenance'
        WHEN EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 11 AND 14 THEN 'Midday Lunch Peak'
        WHEN EXTRACT(HOUR FROM transaction_timestamp) BETWEEN 19 AND 22 THEN 'Evening Rush Peak'
        ELSE 'Standard Operating Hours'
    END                                                                        AS operating_window
FROM transactions
GROUP BY 1, 8
ORDER BY hour_of_day;

-- @query: Q16 | Day-of-Week Seasonality & Failure Pattern Analysis
SELECT
    EXTRACT(DOW FROM transaction_timestamp)::INT                               AS dow_num,
    TO_CHAR(transaction_timestamp, 'FMDay')                                    AS day_name,
    COUNT(*)                                                                   AS txn_count,
    ROUND(SUM(amount), 2)                                                      AS total_value_usd,
    ROUND(AVG(amount), 2)                                                      AS avg_ticket_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'SUCCESS') / COUNT(*), 2)    AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')  / COUNT(*), 2)    AS failure_rate_pct
FROM transactions
GROUP BY 1, 2
ORDER BY dow_num;

-- @query: Q17 | Daily Transaction Trends Summary (Top 15 Highest-Volume Days)
SELECT
    CAST(transaction_timestamp AS DATE)                                        AS txn_date,
    TO_CHAR(transaction_timestamp, 'Dy')                                       AS dow,
    COUNT(*)                                                                   AS daily_txns,
    ROUND(SUM(amount), 2)                                                      AS daily_value_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'SUCCESS') / COUNT(*), 2)    AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')  / COUNT(*), 2)    AS failure_rate_pct
FROM transactions
GROUP BY 1, 2
ORDER BY daily_value_usd DESC
LIMIT 15;

-- @query: Q18 | Daily Time-Series with 7-Day & 30-Day Rolling Averages and Cumulative TPV
WITH daily AS (
    SELECT
        CAST(transaction_timestamp AS DATE)                                    AS txn_date,
        COUNT(*)                                                               AS daily_txns,
        ROUND(SUM(amount), 2)                                                  AS daily_value_usd,
        ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED') / COUNT(*), 2) AS daily_fail_rate_pct
    FROM transactions
    GROUP BY 1
)
SELECT
    txn_date,
    daily_txns,
    daily_value_usd,
    daily_fail_rate_pct,
    ROUND(AVG(daily_value_usd) OVER (ORDER BY txn_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2)   AS rolling_7d_avg_value,
    ROUND(AVG(daily_value_usd) OVER (ORDER BY txn_date ROWS BETWEEN 29 PRECEDING AND CURRENT ROW), 2)  AS rolling_30d_avg_value,
    ROUND(AVG(daily_fail_rate_pct) OVER (ORDER BY txn_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS rolling_7d_fail_rate,
    ROUND(SUM(daily_value_usd) OVER (ORDER BY txn_date ROWS UNBOUNDED PRECEDING), 2)                   AS cumulative_tpv_usd
FROM daily
ORDER BY txn_date DESC
LIMIT 30;

-- @query: Q19 | Monthly Transaction Volume, Value, and MoM Growth Using LAG
WITH monthly AS (
    SELECT
        DATE_TRUNC('month', transaction_timestamp)::DATE                       AS month_start,
        TO_CHAR(transaction_timestamp, 'YYYY-MM')                              AS year_month,
        COUNT(*)                                                               AS monthly_txns,
        ROUND(SUM(amount), 2)                                                  AS monthly_value_usd,
        ROUND(SUM(amount) FILTER (WHERE status = 'SUCCESS'), 2)                AS settled_value_usd,
        ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'SUCCESS') / COUNT(*), 2) AS success_rate_pct,
        ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')  / COUNT(*), 2) AS failure_rate_pct,
        COUNT(DISTINCT customer_id)                                            AS active_customers
    FROM transactions
    GROUP BY 1, 2
)
SELECT
    year_month,
    monthly_txns,
    monthly_value_usd,
    settled_value_usd,
    success_rate_pct,
    failure_rate_pct,
    active_customers,
    ROUND(100.0 * (monthly_txns - LAG(monthly_txns) OVER (ORDER BY month_start))
          / NULLIF(LAG(monthly_txns) OVER (ORDER BY month_start), 0), 2)       AS mom_volume_growth_pct,
    ROUND(100.0 * (monthly_value_usd - LAG(monthly_value_usd) OVER (ORDER BY month_start))
          / NULLIF(LAG(monthly_value_usd) OVER (ORDER BY month_start), 0), 2)  AS mom_value_growth_pct
FROM monthly
ORDER BY month_start;

-- @query: Q20 | Monthly Running Totals, 3-Month Rolling Avg, and Next-Month Forward Comparison (LEAD)
WITH monthly AS (
    SELECT
        DATE_TRUNC('month', transaction_timestamp)::DATE AS month_start,
        TO_CHAR(transaction_timestamp, 'YYYY-MM')        AS year_month,
        ROUND(SUM(amount), 2)                            AS monthly_value_usd,
        COUNT(*)                                         AS monthly_txns
    FROM transactions
    GROUP BY 1, 2
)
SELECT
    year_month,
    monthly_txns,
    monthly_value_usd,
    ROUND(SUM(monthly_value_usd) OVER (ORDER BY month_start ROWS UNBOUNDED PRECEDING), 2)        AS ytd_running_tpv_usd,
    ROUND(AVG(monthly_value_usd) OVER (ORDER BY month_start ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS rolling_3m_avg_value,
    LEAD(monthly_value_usd) OVER (ORDER BY month_start)                                          AS next_month_value_usd
FROM monthly
ORDER BY month_start;

-- @query: Q21 | Customer Transaction Frequency Distribution (Activity Buckets)
WITH cust_freq AS (
    SELECT
        customer_id,
        COUNT(*)              AS txn_count,
        ROUND(SUM(amount), 2) AS total_spend_usd
    FROM transactions
    GROUP BY customer_id
)
SELECT
    CASE
        WHEN txn_count = 1              THEN '1 Txn (One-Time)'
        WHEN txn_count BETWEEN 2 AND 5  THEN '2-5 Txns (Occasional)'
        WHEN txn_count BETWEEN 6 AND 15 THEN '6-15 Txns (Regular)'
        WHEN txn_count BETWEEN 16 AND 30 THEN '16-30 Txns (Frequent)'
        ELSE '31+ Txns (Power User)'
    END                                                                        AS frequency_bucket,
    COUNT(*)                                                                   AS customer_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)                         AS customer_share_pct,
    SUM(txn_count)                                                             AS total_txns,
    ROUND(SUM(total_spend_usd), 2)                                             AS total_spend_usd,
    ROUND(AVG(total_spend_usd), 2)                                             AS avg_customer_spend_usd
FROM cust_freq
GROUP BY 1
ORDER BY MIN(txn_count);

-- @query: Q22 | Customer Segment Performance & Value Contribution
SELECT
    c.customer_segment,
    COUNT(DISTINCT c.customer_id)                                              AS total_customers_in_segment,
    COUNT(DISTINCT t.customer_id)                                              AS transacting_customers,
    COUNT(t.transaction_id)                                                    AS total_txns,
    ROUND(COUNT(t.transaction_id)::NUMERIC / NULLIF(COUNT(DISTINCT t.customer_id), 0), 2) AS txns_per_active_customer,
    ROUND(SUM(t.amount), 2)                                                    AS total_value_usd,
    ROUND(100.0 * SUM(t.amount) / SUM(SUM(t.amount)) OVER (), 2)               AS value_share_pct,
    ROUND(AVG(t.amount), 2)                                                    AS avg_ticket_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS') / COUNT(*), 2)  AS success_rate_pct
FROM customers c
LEFT JOIN transactions t ON c.customer_id = t.customer_id
GROUP BY c.customer_segment
ORDER BY total_value_usd DESC;

-- @query: Q23 | Repeat Customer Analysis & Inter-Transaction Time Gap Using ROW_NUMBER and LAG
WITH ordered_txns AS (
    SELECT
        customer_id,
        transaction_id,
        transaction_timestamp,
        amount,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY transaction_timestamp) AS txn_seq,
        LAG(transaction_timestamp) OVER (PARTITION BY customer_id ORDER BY transaction_timestamp) AS prev_ts
    FROM transactions
    WHERE status = 'SUCCESS'
),
cust_summary AS (
    SELECT
        customer_id,
        MAX(txn_seq) AS success_txns,
        AVG(EXTRACT(EPOCH FROM (transaction_timestamp - prev_ts)) / 86400.0) AS avg_days_between_txns
    FROM ordered_txns
    GROUP BY customer_id
)
SELECT
    CASE WHEN success_txns = 1 THEN 'Single-Purchase Customer' ELSE 'Repeat Customer (2+)' END AS customer_type,
    COUNT(*)                                                                   AS customer_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)                         AS share_of_customers_pct,
    ROUND(AVG(success_txns), 2)                                                AS avg_successful_txns,
    ROUND(AVG(avg_days_between_txns)::NUMERIC, 2)                              AS avg_days_between_purchases
FROM cust_summary
GROUP BY 1
ORDER BY customer_count DESC;

-- @query: Q24 | RFM Customer Behavioral Segmentation (Recency, Frequency, Monetary)
WITH ref_date AS (
    SELECT MAX(transaction_timestamp)::DATE AS max_date FROM transactions
),
rfm_raw AS (
    SELECT
        t.customer_id,
        (r.max_date - MAX(t.transaction_timestamp)::DATE)                      AS recency_days,
        COUNT(*)                                                               AS frequency,
        ROUND(SUM(t.amount), 2)                                                AS monetary_usd
    FROM transactions t
    CROSS JOIN ref_date r
    WHERE t.status = 'SUCCESS'
    GROUP BY t.customer_id, r.max_date
),
rfm_scored AS (
    SELECT
        *,
        NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
        NTILE(5) OVER (ORDER BY frequency ASC)     AS f_score,
        NTILE(5) OVER (ORDER BY monetary_usd ASC)  AS m_score
    FROM rfm_raw
),
segmented AS (
    SELECT
        *,
        CASE
            WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4 THEN 'Champions'
            WHEN r_score >= 3 AND f_score >= 3                  THEN 'Loyal Active'
            WHEN r_score >= 4 AND f_score <= 2                  THEN 'Promising / Recent'
            WHEN r_score <= 2 AND f_score >= 3                  THEN 'At-Risk High Value'
            ELSE 'Hibernating / Low Activity'
        END AS rfm_segment
    FROM rfm_scored
)
SELECT
    rfm_segment,
    COUNT(*)                        AS customer_count,
    ROUND(AVG(recency_days), 1)     AS avg_recency_days,
    ROUND(AVG(frequency), 1)        AS avg_frequency,
    ROUND(AVG(monetary_usd), 2)     AS avg_monetary_usd,
    ROUND(SUM(monetary_usd), 2)     AS total_segment_value_usd
FROM segmented
GROUP BY rfm_segment
ORDER BY total_segment_value_usd DESC;

-- @query: Q25 | Refund Summary by Reason, Type (Full vs Partial), and Status
SELECT
    refund_reason,
    refund_type,
    COUNT(*)                                                                   AS refund_requests,
    COUNT(*) FILTER (WHERE refund_status = 'PROCESSED')                        AS processed_count,
    ROUND(SUM(refund_amount) FILTER (WHERE refund_status = 'PROCESSED'), 2)    AS processed_refund_usd,
    ROUND(AVG(refund_amount) FILTER (WHERE refund_status = 'PROCESSED'), 2)    AS avg_refund_usd,
    ROUND(AVG(EXTRACT(EPOCH FROM (completed_at - initiated_at)) / 3600.0)
          FILTER (WHERE refund_status = 'PROCESSED')::NUMERIC, 1)              AS avg_turnaround_hours
FROM refunds
GROUP BY refund_reason, refund_type
ORDER BY processed_refund_usd DESC;

-- @query: Q26 | Reversal Analysis by Payment Method and Gateway Provider
SELECT
    pm.method_name,
    t.gateway_provider,
    COUNT(*)                                                                   AS total_txns,
    COUNT(*) FILTER (WHERE t.status = 'REVERSED')                              AS reversed_txns,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'REVERSED') / COUNT(*), 2) AS reversal_rate_pct,
    ROUND(COALESCE(SUM(t.amount) FILTER (WHERE t.status = 'REVERSED'), 0), 2)  AS reversed_value_usd
FROM transactions t
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
GROUP BY pm.method_name, t.gateway_provider
ORDER BY reversed_value_usd DESC;

-- @query: Q27 | Refund Rate by Merchant Category (Multi-Table Join)
SELECT
    m.merchant_category,
    COUNT(t.transaction_id) FILTER (WHERE t.status = 'SUCCESS')                AS successful_txns,
    COUNT(r.refund_id) FILTER (WHERE r.refund_status = 'PROCESSED')            AS processed_refunds,
    ROUND(100.0 * COUNT(r.refund_id) FILTER (WHERE r.refund_status = 'PROCESSED')
          / NULLIF(COUNT(t.transaction_id) FILTER (WHERE t.status = 'SUCCESS'), 0), 2) AS refund_rate_pct,
    ROUND(SUM(t.amount) FILTER (WHERE t.status = 'SUCCESS'), 2)                AS settled_value_usd,
    ROUND(COALESCE(SUM(r.refund_amount) FILTER (WHERE r.refund_status = 'PROCESSED'), 0), 2) AS refunded_value_usd,
    ROUND(100.0 * COALESCE(SUM(r.refund_amount) FILTER (WHERE r.refund_status = 'PROCESSED'), 0)
          / NULLIF(SUM(t.amount) FILTER (WHERE t.status = 'SUCCESS'), 0), 2)   AS refund_value_rate_pct
FROM transactions t
JOIN merchants m ON t.merchant_id = m.merchant_id
LEFT JOIN refunds r ON t.transaction_id = r.transaction_id
GROUP BY m.merchant_category
ORDER BY refund_rate_pct DESC;

-- @query: Q28 | Gateway Version Operational Impact (v3.2 Modern vs v2.8 Standard vs v1.9 Legacy)
SELECT
    m.gateway_version,
    COUNT(DISTINCT m.merchant_id)                                              AS merchant_count,
    COUNT(t.transaction_id)                                                    AS txn_count,
    ROUND(SUM(t.amount), 2)                                                    AS attempted_value_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS') / COUNT(*), 2)  AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED')  / COUNT(*), 2)  AS failure_rate_pct,
    ROUND(SUM(t.amount) FILTER (WHERE t.status = 'FAILED'), 2)                 AS failed_value_usd
FROM transactions t
JOIN merchants m ON t.merchant_id = m.merchant_id
GROUP BY m.gateway_version
ORDER BY failure_rate_pct DESC;

-- @query: Q29 | Overnight Bank Maintenance Window (01:00-03:59) vs Daytime Failure Comparison
SELECT
    pm.method_name,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED'
          AND EXTRACT(HOUR FROM t.transaction_timestamp) BETWEEN 1 AND 3)
          / NULLIF(COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM t.transaction_timestamp) BETWEEN 1 AND 3), 0), 2) AS maint_window_fail_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED'
          AND EXTRACT(HOUR FROM t.transaction_timestamp) BETWEEN 9 AND 17)
          / NULLIF(COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM t.transaction_timestamp) BETWEEN 9 AND 17), 0), 2) AS daytime_fail_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED'
          AND EXTRACT(HOUR FROM t.transaction_timestamp) BETWEEN 19 AND 22)
          / NULLIF(COUNT(*) FILTER (WHERE EXTRACT(HOUR FROM t.transaction_timestamp) BETWEEN 19 AND 22), 0), 2) AS evening_peak_fail_pct
FROM transactions t
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
GROUP BY pm.method_name
ORDER BY maint_window_fail_pct DESC;

-- @query: Q30 | Transaction Lifecycle Transition Audit (Status History Table)
SELECT
    COALESCE(previous_status, '(START)') AS from_status,
    new_status                           AS to_status,
    changed_by,
    COUNT(*)                             AS transition_count
FROM transaction_status_history
GROUP BY 1, 2, 3
ORDER BY transition_count DESC;

-- @query: Q31 | Anomaly Detection (1): Category-Adjusted Z-Score & IQR High-Value Outliers
-- NOTE: Flags statistical value anomalies for review — NOT confirmed fraud.
WITH cat_stats AS (
    SELECT
        m.merchant_category,
        AVG(t.amount)                                                           AS cat_mean,
        STDDEV_SAMP(t.amount)                                                   AS cat_std,
        PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY t.amount)                  AS q1,
        PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY t.amount)                  AS q3
    FROM transactions t
    JOIN merchants m ON t.merchant_id = m.merchant_id
    GROUP BY m.merchant_category
)
SELECT
    t.transaction_id,
    t.customer_id,
    m.merchant_name,
    m.merchant_category,
    t.amount,
    t.status,
    ROUND(cs.cat_mean::NUMERIC, 2)                                              AS category_mean_usd,
    ROUND(((t.amount - cs.cat_mean) / NULLIF(cs.cat_std, 0))::NUMERIC, 2)       AS z_score,
    ROUND((cs.q3 + 3.0 * (cs.q3 - cs.q1))::NUMERIC, 2)                          AS extreme_iqr_fence_usd
FROM transactions t
JOIN merchants m  ON t.merchant_id = m.merchant_id
JOIN cat_stats cs ON m.merchant_category = cs.merchant_category
WHERE ((t.amount - cs.cat_mean) / NULLIF(cs.cat_std, 0)) > 4.0
  AND t.amount > (cs.q3 + 3.0 * (cs.q3 - cs.q1))
ORDER BY z_score DESC
LIMIT 25;

-- @query: Q32 | Anomaly Detection (2): High-Velocity Customer Burst Detection (Rolling 3-Hour Window)
-- NOTE: Identifies unusual transaction frequency bursts for triage — NOT confirmed fraud.
WITH burst_window AS (
    SELECT
        customer_id,
        transaction_id,
        transaction_timestamp,
        amount,
        COUNT(*) OVER (
            PARTITION BY customer_id
            ORDER BY transaction_timestamp
            RANGE BETWEEN INTERVAL '3 hours' PRECEDING AND CURRENT ROW
        ) AS txns_in_3h_window,
        SUM(amount) OVER (
            PARTITION BY customer_id
            ORDER BY transaction_timestamp
            RANGE BETWEEN INTERVAL '3 hours' PRECEDING AND CURRENT ROW
        ) AS value_in_3h_window
    FROM transactions
)
SELECT
    customer_id,
    MAX(txns_in_3h_window)            AS peak_txns_in_3h,
    ROUND(MAX(value_in_3h_window), 2) AS peak_3h_value_usd,
    MIN(transaction_timestamp)        AS first_burst_ts,
    MAX(transaction_timestamp)        AS last_burst_ts
FROM burst_window
WHERE txns_in_3h_window >= 8
GROUP BY customer_id
ORDER BY peak_txns_in_3h DESC, peak_3h_value_usd DESC
LIMIT 25;

-- @query: Q33 | Anomaly Detection (3): Repeated Failed Payment Attempts Within 1-Hour Rolling Window
-- NOTE: Identifies unusual failure streaks (e.g., potential credential/card testing or UX loop), NOT confirmed fraud.
WITH failed_bursts AS (
    SELECT
        customer_id,
        transaction_id,
        transaction_timestamp,
        failure_reason,
        COUNT(*) OVER (
            PARTITION BY customer_id
            ORDER BY transaction_timestamp
            RANGE BETWEEN INTERVAL '1 hour' PRECEDING AND CURRENT ROW
        ) AS failures_in_1h
    FROM transactions
    WHERE status = 'FAILED'
)
SELECT
    customer_id,
    MAX(failures_in_1h)                                           AS max_failures_in_1h,
    COUNT(*)                                                      AS total_flagged_failed_txns,
    STRING_AGG(DISTINCT failure_reason, ', ')                     AS observed_failure_reasons
FROM failed_bursts
WHERE failures_in_1h >= 4
GROUP BY customer_id
ORDER BY max_failures_in_1h DESC
LIMIT 25;

-- @query: Q34 | Anomaly Detection (4): Time-Series Rolling Baseline Spike Detection (Outage Identification)
WITH daily_rates AS (
    SELECT
        CAST(transaction_timestamp AS DATE)                                    AS txn_date,
        COUNT(*)                                                               AS daily_txns,
        ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED') / COUNT(*), 2) AS fail_rate_pct,
        ROUND(SUM(amount) FILTER (WHERE status = 'FAILED'), 2)                 AS failed_value_usd
    FROM transactions
    GROUP BY 1
),
baseline AS (
    SELECT
        txn_date,
        daily_txns,
        fail_rate_pct,
        failed_value_usd,
        AVG(fail_rate_pct) OVER (ORDER BY txn_date ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING)        AS prior_14d_avg,
        STDDEV_SAMP(fail_rate_pct) OVER (ORDER BY txn_date ROWS BETWEEN 14 PRECEDING AND 1 PRECEDING) AS prior_14d_std
    FROM daily_rates
)
SELECT
    txn_date,
    daily_txns,
    fail_rate_pct,
    ROUND(prior_14d_avg::NUMERIC, 2)                                           AS prior_14d_baseline_pct,
    ROUND(((fail_rate_pct - prior_14d_avg) / NULLIF(prior_14d_std, 0))::NUMERIC, 2) AS rolling_z_score,
    failed_value_usd
FROM baseline
WHERE prior_14d_std IS NOT NULL
  AND ((fail_rate_pct - prior_14d_avg) / NULLIF(prior_14d_std, 0)) > 2.5
ORDER BY rolling_z_score DESC;

-- @query: Q35 | Duplicate & Potential Double-Charge Pattern Check (Same Customer, Merchant, Amount within 5 mins)
WITH ordered AS (
    SELECT
        transaction_id,
        customer_id,
        merchant_id,
        amount,
        status,
        transaction_timestamp,
        LAG(transaction_id)        OVER (PARTITION BY customer_id, merchant_id, amount ORDER BY transaction_timestamp) AS prev_txn_id,
        LAG(transaction_timestamp) OVER (PARTITION BY customer_id, merchant_id, amount ORDER BY transaction_timestamp) AS prev_ts
    FROM transactions
)
SELECT
    transaction_id,
    prev_txn_id,
    customer_id,
    merchant_id,
    amount,
    status,
    transaction_timestamp,
    prev_ts,
    ROUND(EXTRACT(EPOCH FROM (transaction_timestamp - prev_ts))::NUMERIC, 1) AS seconds_apart
FROM ordered
WHERE prev_ts IS NOT NULL
  AND EXTRACT(EPOCH FROM (transaction_timestamp - prev_ts)) <= 300
ORDER BY seconds_apart ASC
LIMIT 25;

-- @query: Q36 | Transaction Value Distribution Across Ticket-Size Brackets
SELECT
    CASE
        WHEN amount < 25                 THEN '1. Micro (< $25)'
        WHEN amount >= 25  AND amount < 75   THEN '2. Small ($25-$74.99)'
        WHEN amount >= 75  AND amount < 200  THEN '3. Medium ($75-$199.99)'
        WHEN amount >= 200 AND amount < 500  THEN '4. High ($200-$499.99)'
        WHEN amount >= 500 AND amount < 1500 THEN '5. Very High ($500-$1,499.99)'
        ELSE '6. Enterprise / Jumbo ($1,500+)'
    END                                                                        AS ticket_bracket,
    COUNT(*)                                                                   AS txn_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)                         AS volume_share_pct,
    ROUND(SUM(amount), 2)                                                      AS total_value_usd,
    ROUND(100.0 * SUM(amount) / SUM(SUM(amount)) OVER (), 2)                   AS value_share_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'SUCCESS') / COUNT(*), 2)    AS success_rate_pct,
    ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED')  / COUNT(*), 2)    AS failure_rate_pct
FROM transactions
GROUP BY 1
ORDER BY 1;

-- @query: Q37 | Regional Customer & Merchant Cross-Performance Ranking
SELECT
    c.region                                                                   AS customer_region,
    COUNT(t.transaction_id)                                                    AS txn_count,
    COUNT(DISTINCT t.customer_id)                                              AS active_customers,
    ROUND(SUM(t.amount), 2)                                                    AS total_value_usd,
    ROUND(AVG(t.amount), 2)                                                    AS avg_ticket_usd,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'SUCCESS') / COUNT(*), 2)  AS success_rate_pct,
    RANK() OVER (ORDER BY SUM(t.amount) DESC)                                  AS value_rank
FROM transactions t
JOIN customers c ON t.customer_id = c.customer_id
GROUP BY c.region
ORDER BY value_rank;

-- @query: Q38 | Customers Spending Significantly Above Their Segment Average (Correlated Subquery Style)
WITH cust_totals AS (
    SELECT
        c.customer_id,
        c.full_name,
        c.customer_segment,
        COUNT(t.transaction_id) AS txn_count,
        SUM(t.amount)           AS total_spend
    FROM transactions t
    JOIN customers c ON t.customer_id = c.customer_id
    WHERE t.status = 'SUCCESS'
    GROUP BY c.customer_id, c.full_name, c.customer_segment
),
seg_avg AS (
    SELECT
        customer_segment,
        AVG(total_spend) AS avg_seg_spend
    FROM cust_totals
    GROUP BY customer_segment
)
SELECT
    ct.customer_id,
    ct.full_name,
    ct.customer_segment,
    ct.txn_count,
    ROUND(ct.total_spend, 2)                       AS total_spend_usd,
    ROUND(sa.avg_seg_spend, 2)                     AS segment_avg_spend_usd,
    ROUND(ct.total_spend / sa.avg_seg_spend, 2)    AS multiple_of_segment_avg
FROM cust_totals ct
JOIN seg_avg sa ON ct.customer_segment = sa.customer_segment
WHERE ct.total_spend > sa.avg_seg_spend * 4.0
ORDER BY multiple_of_segment_avg DESC
LIMIT 20;

-- @query: Q39 | Net Settled Revenue & Processing Fee Margin by Payment Method and Merchant Tier
SELECT
    m.merchant_tier,
    pm.method_name,
    COUNT(t.transaction_id)                                                    AS settled_txns,
    ROUND(SUM(t.amount), 2)                                                    AS settled_tpv_usd,
    ROUND(SUM(t.processing_fee_usd), 2)                                        AS processing_fees_usd,
    ROUND(SUM(t.amount * m.mdr_rate_pct / 100.0), 2)                           AS gross_mdr_revenue_usd,
    ROUND(SUM(t.amount * m.mdr_rate_pct / 100.0) - SUM(t.processing_fee_usd), 2) AS net_fee_spread_usd
FROM transactions t
JOIN merchants m        ON t.merchant_id = m.merchant_id
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
WHERE t.status = 'SUCCESS'
GROUP BY m.merchant_tier, pm.method_name
ORDER BY settled_tpv_usd DESC;

-- @query: Q40 | Customer Acquisition Cohort Monthly Retention Matrix (First 6 Months of Window)
WITH first_txn AS (
    SELECT
        customer_id,
        DATE_TRUNC('month', MIN(transaction_timestamp))::DATE AS cohort_month
    FROM transactions
    WHERE status = 'SUCCESS'
    GROUP BY customer_id
),
activity AS (
    SELECT
        f.cohort_month,
        DATE_TRUNC('month', t.transaction_timestamp)::DATE    AS activity_month,
        (EXTRACT(YEAR FROM AGE(DATE_TRUNC('month', t.transaction_timestamp), f.cohort_month)) * 12
         + EXTRACT(MONTH FROM AGE(DATE_TRUNC('month', t.transaction_timestamp), f.cohort_month)))::INT AS month_offset,
        COUNT(DISTINCT t.customer_id)                         AS active_customers
    FROM transactions t
    JOIN first_txn f ON t.customer_id = f.customer_id
    WHERE t.status = 'SUCCESS'
    GROUP BY 1, 2, 3
)
SELECT
    TO_CHAR(cohort_month, 'YYYY-MM')                                           AS cohort,
    MAX(active_customers) FILTER (WHERE month_offset = 0)                      AS m0_customers,
    ROUND(100.0 * MAX(active_customers) FILTER (WHERE month_offset = 1) / NULLIF(MAX(active_customers) FILTER (WHERE month_offset = 0), 0), 1) AS m1_ret_pct,
    ROUND(100.0 * MAX(active_customers) FILTER (WHERE month_offset = 2) / NULLIF(MAX(active_customers) FILTER (WHERE month_offset = 0), 0), 1) AS m2_ret_pct,
    ROUND(100.0 * MAX(active_customers) FILTER (WHERE month_offset = 3) / NULLIF(MAX(active_customers) FILTER (WHERE month_offset = 0), 0), 1) AS m3_ret_pct,
    ROUND(100.0 * MAX(active_customers) FILTER (WHERE month_offset = 6) / NULLIF(MAX(active_customers) FILTER (WHERE month_offset = 0), 0), 1) AS m6_ret_pct
FROM activity
WHERE cohort_month BETWEEN DATE '2025-12-01' AND DATE '2026-05-01'
GROUP BY cohort_month
ORDER BY cohort_month;

-- @query: Q41 | Reference ID Uniqueness & Data Integrity Verification Audit
SELECT
    'Unique transaction_reference_id Violations' AS integrity_check,
    COUNT(*)                                     AS violation_count
FROM (
    SELECT transaction_reference_id
    FROM transactions
    GROUP BY transaction_reference_id
    HAVING COUNT(*) > 1
) d
UNION ALL
SELECT
    'Refunds Exceeding Original Transaction Amount',
    COUNT(*)
FROM refunds r
JOIN transactions t ON r.transaction_id = t.transaction_id
WHERE r.refund_amount > t.amount
UNION ALL
SELECT
    'Refunds with Completed Before Initiated',
    COUNT(*)
FROM refunds
WHERE completed_at IS NOT NULL AND completed_at < initiated_at
UNION ALL
SELECT
    'Failed Transactions Missing Failure Reason',
    COUNT(*)
FROM transactions
WHERE status = 'FAILED' AND (failure_reason IS NULL OR TRIM(failure_reason) = '');

-- @query: Q42 | Sept 14-15 Gateway Outage Incident Root-Cause Forensics
SELECT
    CAST(t.transaction_timestamp AS DATE)                                      AS incident_date,
    t.gateway_provider,
    pm.method_name,
    COUNT(*)                                                                   AS txn_count,
    COUNT(*) FILTER (WHERE t.status = 'FAILED')                                AS failed_txns,
    ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'FAILED') / COUNT(*), 2)   AS failure_rate_pct,
    ROUND(SUM(t.amount) FILTER (WHERE t.status = 'FAILED'), 2)                 AS failed_value_usd
FROM transactions t
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
WHERE t.transaction_timestamp >= TIMESTAMP '2026-09-13 00:00:00'
  AND t.transaction_timestamp <  TIMESTAMP '2026-09-17 00:00:00'
GROUP BY 1, 2, 3
HAVING COUNT(*) >= 15
ORDER BY incident_date, failure_rate_pct DESC;

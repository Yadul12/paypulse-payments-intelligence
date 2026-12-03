-- =============================================================================
-- PayPulse: Digital Payments & Transaction Intelligence
-- File: sql/02_views.sql
-- Purpose: Reusable analytical views ensuring 100% consistent KPI definitions
--          across SQL reporting, Python verification, Power BI, and Streamlit.
-- =============================================================================

CREATE OR REPLACE VIEW vw_enriched_transactions AS
SELECT
    t.transaction_id,
    t.transaction_reference_id,
    t.transaction_timestamp,
    CAST(t.transaction_timestamp AS DATE)                         AS transaction_date,
    DATE_TRUNC('month', t.transaction_timestamp)::DATE            AS transaction_month,
    EXTRACT(HOUR FROM t.transaction_timestamp)::INT               AS transaction_hour,
    EXTRACT(DOW FROM t.transaction_timestamp)::INT                AS day_of_week_num,
    TO_CHAR(t.transaction_timestamp, 'FMDay')                     AS day_of_week_name,
    t.amount,
    t.currency,
    t.status,
    t.failure_reason,
    t.channel,
    t.device_type,
    t.gateway_provider,
    t.processing_fee_usd,
    t.attempt_count,
    t.is_synthetic,
    c.customer_id,
    c.full_name                                                   AS customer_name,
    c.region                                                      AS customer_region,
    c.customer_segment,
    c.kyc_tier,
    c.risk_tier,
    c.signup_date,
    m.merchant_id,
    m.merchant_name,
    m.merchant_category,
    m.merchant_tier,
    m.region                                                      AS merchant_region,
    m.mdr_rate_pct,
    m.settlement_cycle_days,
    m.gateway_version,
    pm.payment_method_id,
    pm.method_code,
    pm.method_name,
    pm.rail_category,
    r.refund_id,
    COALESCE(r.refund_amount, 0.00)                               AS refund_amount,
    r.refund_type,
    r.refund_reason,
    r.refund_status
FROM transactions t
JOIN customers c        ON t.customer_id       = c.customer_id
JOIN merchants m        ON t.merchant_id       = m.merchant_id
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
LEFT JOIN refunds r     ON t.transaction_id    = r.transaction_id;

CREATE OR REPLACE VIEW vw_executive_kpis AS
WITH txn_agg AS (
    SELECT
        COUNT(*)                                                  AS total_transactions,
        COUNT(*) FILTER (WHERE status = 'SUCCESS')                AS successful_transactions,
        COUNT(*) FILTER (WHERE status = 'FAILED')                 AS failed_transactions,
        COUNT(*) FILTER (WHERE status = 'REVERSED')               AS reversed_transactions,
        COUNT(*) FILTER (WHERE status = 'PENDING')                AS pending_transactions,
        SUM(amount)                                               AS total_transaction_value,
        SUM(amount) FILTER (WHERE status = 'SUCCESS')             AS successful_transaction_value,
        SUM(amount) FILTER (WHERE status = 'FAILED')              AS failed_transaction_value,
        SUM(amount) FILTER (WHERE status = 'REVERSED')            AS reversed_transaction_value,
        AVG(amount)                                               AS average_transaction_value,
        SUM(processing_fee_usd)                                   AS total_processing_fees,
        COUNT(DISTINCT customer_id)                               AS unique_customers,
        COUNT(DISTINCT merchant_id)                               AS active_merchants
    FROM transactions
),
ref_agg AS (
    SELECT
        COUNT(*) FILTER (WHERE refund_status = 'PROCESSED')       AS processed_refund_count,
        COALESCE(SUM(refund_amount) FILTER (WHERE refund_status = 'PROCESSED'), 0) AS total_refund_value,
        COUNT(*)                                                  AS total_refund_requests
    FROM refunds
)
SELECT
    t.total_transactions,
    t.successful_transactions,
    t.failed_transactions,
    t.reversed_transactions,
    t.pending_transactions,
    ROUND(100.0 * t.successful_transactions / NULLIF(t.total_transactions, 0), 4) AS success_rate_pct,
    ROUND(100.0 * t.failed_transactions     / NULLIF(t.total_transactions, 0), 4) AS failure_rate_pct,
    ROUND(100.0 * t.reversed_transactions   / NULLIF(t.total_transactions, 0), 4) AS reversal_rate_pct,
    ROUND(t.total_transaction_value, 2)                           AS total_transaction_value,
    ROUND(t.successful_transaction_value, 2)                      AS successful_transaction_value,
    ROUND(t.failed_transaction_value, 2)                          AS failed_transaction_value,
    ROUND(t.reversed_transaction_value, 2)                        AS reversed_transaction_value,
    ROUND(t.average_transaction_value, 2)                         AS average_transaction_value,
    ROUND(t.total_processing_fees, 2)                             AS total_processing_fees,
    r.processed_refund_count,
    ROUND(r.total_refund_value, 2)                                AS total_refund_value,
    ROUND(100.0 * r.processed_refund_count / NULLIF(t.successful_transactions, 0), 4) AS refund_rate_pct,
    ROUND(100.0 * r.total_refund_value     / NULLIF(t.successful_transaction_value, 0), 4) AS refund_value_rate_pct,
    t.unique_customers,
    t.active_merchants
FROM txn_agg t
CROSS JOIN ref_agg r;

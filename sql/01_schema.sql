-- =============================================================================
-- PayPulse: Digital Payments & Transaction Intelligence
-- File: sql/01_schema.sql
-- Purpose: Normalized 7-table PostgreSQL relational schema with primary keys,
--          foreign keys, domain CHECK constraints, UNIQUE constraints, and
--          analytical B-tree / composite indexes.
-- Note:    All data loaded into this schema is 100% SYNTHETIC.
-- =============================================================================

DROP TABLE IF EXISTS transaction_status_history CASCADE;
DROP TABLE IF EXISTS refunds CASCADE;
DROP TABLE IF EXISTS payment_attempts CASCADE;
DROP TABLE IF EXISTS transactions CASCADE;
DROP TABLE IF EXISTS payment_methods CASCADE;
DROP TABLE IF EXISTS merchants CASCADE;
DROP TABLE IF EXISTS customers CASCADE;

-- -----------------------------------------------------------------------------
-- 1. payment_methods (Reference Dimension)
-- -----------------------------------------------------------------------------
CREATE TABLE payment_methods (
    payment_method_id           SMALLINT PRIMARY KEY,
    method_code                 VARCHAR(30)  NOT NULL UNIQUE,
    method_name                 VARCHAR(50)  NOT NULL UNIQUE,
    rail_category               VARCHAR(30)  NOT NULL,
    processing_fee_pct          NUMERIC(5,3) NOT NULL CHECK (processing_fee_pct >= 0 AND processing_fee_pct <= 10),
    fixed_fee_usd               NUMERIC(6,2) NOT NULL CHECK (fixed_fee_usd >= 0),
    supports_instant_settlement BOOLEAN      NOT NULL,
    requires_3ds_or_otp         BOOLEAN      NOT NULL
);

-- -----------------------------------------------------------------------------
-- 2. customers (Entity Dimension - 10,000 synthetic accounts)
-- -----------------------------------------------------------------------------
CREATE TABLE customers (
    customer_id          VARCHAR(16)  PRIMARY KEY,
    full_name            VARCHAR(100) NOT NULL,
    email                VARCHAR(120) NOT NULL UNIQUE,
    region               VARCHAR(40)  NOT NULL,
    customer_segment     VARCHAR(30)  NOT NULL CHECK (
                             customer_segment IN (
                                 'Retail Standard', 'Mass Affluent',
                                 'New-to-Digital', 'SMB Business', 'Premium'
                             )
                         ),
    kyc_tier             VARCHAR(20)  NOT NULL,
    acquisition_channel  VARCHAR(30)  NOT NULL,
    signup_date          DATE         NOT NULL,
    is_active            BOOLEAN      NOT NULL DEFAULT TRUE,
    risk_tier            VARCHAR(15)  NOT NULL CHECK (risk_tier IN ('Low', 'Medium', 'Elevated'))
);

-- -----------------------------------------------------------------------------
-- 3. merchants (Entity Dimension - 1,000 synthetic merchants)
-- -----------------------------------------------------------------------------
CREATE TABLE merchants (
    merchant_id           VARCHAR(16)  PRIMARY KEY,
    merchant_name         VARCHAR(120) NOT NULL,
    merchant_category     VARCHAR(40)  NOT NULL,
    merchant_tier         VARCHAR(20)  NOT NULL CHECK (
                              merchant_tier IN ('Enterprise', 'Mid-Market', 'Small Business')
                          ),
    region                VARCHAR(40)  NOT NULL,
    onboarding_date       DATE         NOT NULL,
    mdr_rate_pct          NUMERIC(5,3) NOT NULL CHECK (mdr_rate_pct > 0 AND mdr_rate_pct <= 10),
    settlement_cycle_days SMALLINT     NOT NULL CHECK (settlement_cycle_days BETWEEN 1 AND 7),
    gateway_version       VARCHAR(20)  NOT NULL,
    is_active             BOOLEAN      NOT NULL DEFAULT TRUE
);

-- -----------------------------------------------------------------------------
-- 4. transactions (Core Fact Table - 150,000 cleaned synthetic transactions)
-- -----------------------------------------------------------------------------
CREATE TABLE transactions (
    transaction_id           VARCHAR(20)   PRIMARY KEY,
    transaction_reference_id VARCHAR(32)   NOT NULL UNIQUE,
    customer_id              VARCHAR(16)   NOT NULL REFERENCES customers(customer_id),
    merchant_id              VARCHAR(16)   NOT NULL REFERENCES merchants(merchant_id),
    payment_method_id        SMALLINT      NOT NULL REFERENCES payment_methods(payment_method_id),
    transaction_timestamp    TIMESTAMP     NOT NULL,
    amount                   NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    currency                 CHAR(3)       NOT NULL DEFAULT 'USD',
    status                   VARCHAR(20)   NOT NULL CHECK (
                                 status IN ('SUCCESS', 'FAILED', 'REVERSED', 'PENDING')
                             ),
    failure_reason           VARCHAR(60)   NULL,
    channel                  VARCHAR(30)   NOT NULL,
    device_type              VARCHAR(25)   NOT NULL,
    gateway_provider         VARCHAR(30)   NOT NULL,
    processing_fee_usd       NUMERIC(10,2) NOT NULL CHECK (processing_fee_usd >= 0),
    attempt_count            SMALLINT      NOT NULL CHECK (attempt_count >= 1),
    is_synthetic             BOOLEAN       NOT NULL DEFAULT TRUE,
    CONSTRAINT chk_failure_reason_presence CHECK (
        (status IN ('FAILED', 'REVERSED') AND failure_reason IS NOT NULL)
        OR (status IN ('SUCCESS', 'PENDING') AND failure_reason IS NULL)
    )
);

-- -----------------------------------------------------------------------------
-- 5. payment_attempts (1-to-Many Gateway Attempt Log)
-- -----------------------------------------------------------------------------
CREATE TABLE payment_attempts (
    attempt_id         VARCHAR(24) PRIMARY KEY,
    transaction_id     VARCHAR(20) NOT NULL REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    attempt_number     SMALLINT    NOT NULL CHECK (attempt_number >= 1),
    attempt_timestamp  TIMESTAMP   NOT NULL,
    gateway_provider   VARCHAR(30) NOT NULL,
    gateway_latency_ms INTEGER     NOT NULL CHECK (gateway_latency_ms > 0),
    attempt_status     VARCHAR(20) NOT NULL CHECK (
                           attempt_status IN ('APPROVED', 'DECLINED', 'TIMEOUT', 'ERROR', 'PENDING')
                       ),
    failure_reason     VARCHAR(60) NULL,
    http_status_code   SMALLINT    NOT NULL,
    CONSTRAINT uq_transaction_attempt_num UNIQUE (transaction_id, attempt_number)
);

-- -----------------------------------------------------------------------------
-- 6. refunds (Refund Fact Table linked to SUCCESS transactions)
-- -----------------------------------------------------------------------------
CREATE TABLE refunds (
    refund_id      VARCHAR(20)   PRIMARY KEY,
    transaction_id VARCHAR(20)   NOT NULL REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    refund_amount  NUMERIC(12,2) NOT NULL CHECK (refund_amount > 0),
    refund_type    VARCHAR(15)   NOT NULL CHECK (refund_type IN ('FULL', 'PARTIAL')),
    refund_reason  VARCHAR(50)   NOT NULL,
    refund_status  VARCHAR(20)   NOT NULL CHECK (refund_status IN ('PROCESSED', 'PENDING', 'FAILED')),
    initiated_at   TIMESTAMP     NOT NULL,
    completed_at   TIMESTAMP     NULL,
    CONSTRAINT chk_refund_timeline CHECK (
        completed_at IS NULL OR completed_at >= initiated_at
    )
);

-- -----------------------------------------------------------------------------
-- 7. transaction_status_history (Immutable Lifecycle State Transition Audit)
-- -----------------------------------------------------------------------------
CREATE TABLE transaction_status_history (
    history_id      BIGINT       PRIMARY KEY,
    transaction_id  VARCHAR(20)  NOT NULL REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    previous_status VARCHAR(25)  NULL,
    new_status      VARCHAR(25)  NOT NULL,
    changed_at      TIMESTAMP    NOT NULL,
    changed_by      VARCHAR(40)  NOT NULL,
    notes           VARCHAR(160) NULL
);

-- =============================================================================
-- Strategic Analytical & Operational Indexes
-- =============================================================================
CREATE INDEX idx_customers_segment          ON customers(customer_segment);
CREATE INDEX idx_customers_region           ON customers(region);
CREATE INDEX idx_merchants_category_tier    ON merchants(merchant_category, merchant_tier);
CREATE INDEX idx_merchants_gateway_ver      ON merchants(gateway_version);

CREATE INDEX idx_txn_timestamp              ON transactions(transaction_timestamp);
CREATE INDEX idx_txn_status_ts              ON transactions(status, transaction_timestamp);
CREATE INDEX idx_txn_customer_ts            ON transactions(customer_id, transaction_timestamp);
CREATE INDEX idx_txn_merchant_status        ON transactions(merchant_id, status);
CREATE INDEX idx_txn_pm_status              ON transactions(payment_method_id, status);
CREATE INDEX idx_txn_gateway_ts             ON transactions(gateway_provider, transaction_timestamp);
CREATE INDEX idx_txn_failure_reason         ON transactions(failure_reason) WHERE failure_reason IS NOT NULL;
CREATE INDEX idx_txn_amount                 ON transactions(amount);

CREATE INDEX idx_attempts_txn_id            ON payment_attempts(transaction_id, attempt_number);
CREATE INDEX idx_attempts_status_gw         ON payment_attempts(attempt_status, gateway_provider);
CREATE INDEX idx_attempts_timestamp         ON payment_attempts(attempt_timestamp);

CREATE INDEX idx_refunds_txn_id             ON refunds(transaction_id);
CREATE INDEX idx_refunds_status_init        ON refunds(refund_status, initiated_at);
CREATE INDEX idx_refunds_reason             ON refunds(refund_reason);

CREATE INDEX idx_history_txn_changed        ON transaction_status_history(transaction_id, changed_at);
CREATE INDEX idx_history_new_status         ON transaction_status_history(new_status);

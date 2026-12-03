# PayPulse – Data Dictionary & Data Quality Specification

> **Synthetic Dataset Notice**: All tables described below contain **100% synthetically generated fintech data** (`seed=42`, covering 12 full calendar months from `2025-12-01` through `2026-11-30`). Statistical anomaly outputs represent unusual behavioral or operational patterns for triage and **do not represent confirmed fraud**.

---

## 1. PostgreSQL Relational Warehouse (7 Tables)

### Table 1: `customers` (10,000 rows)
| Column | PostgreSQL Type | Constraints | Description |
|---|---|---|---|
| `customer_id` | `VARCHAR(16)` | `PRIMARY KEY` | Unique customer identifier (`CUST-000001` – `CUST-010000`) |
| `full_name` | `VARCHAR(100)` | `NOT NULL` | Synthetic customer full name |
| `email` | `VARCHAR(120)` | `NOT NULL UNIQUE` | Synthetic demo email address (`*@paypulse-demo.example`) |
| `region` | `VARCHAR(40)` | `NOT NULL` | Geographic region (`West`, `Northeast`, `South`, `Midwest`, `Southwest`) |
| `customer_segment` | `VARCHAR(30)` | `CHECK` | Behavioral/wealth tier (`Retail Standard`, `Mass Affluent`, `New-to-Digital`, `SMB Business`, `Premium`) |
| `kyc_tier` | `VARCHAR(20)` | `NOT NULL` | Identity verification level (`Tier 1 - Basic`, `Tier 2 - Verified`, `Tier 3 - Enhanced`) |
| `acquisition_channel` | `VARCHAR(30)` | `NOT NULL` | Onboarding source (`Organic Mobile`, `Referral`, `Partner Bank`, `Paid Digital`, `Merchant Checkout`) |
| `signup_date` | `DATE` | `NOT NULL` | Account registration date (always ≤ customer's first transaction) |
| `is_active` | `BOOLEAN` | `NOT NULL` | Account active indicator |
| `risk_tier` | `VARCHAR(15)` | `CHECK` | Static onboarding risk tier (`Low`, `Medium`, `Elevated`) |

### Table 2: `merchants` (1,000 rows)
| Column | PostgreSQL Type | Constraints | Description |
|---|---|---|---|
| `merchant_id` | `VARCHAR(16)` | `PRIMARY KEY` | Unique merchant identifier (`MERCH-0001` – `MERCH-1000`) |
| `merchant_name` | `VARCHAR(120)` | `NOT NULL` | Synthetic merchant DBA name |
| `merchant_category` | `VARCHAR(40)` | `NOT NULL` | 10 commercial verticals (`E-Commerce`, `Travel & Hospitality`, `Electronics & Tech`, `Fashion & Apparel`, `Groceries & Supermarkets`, `Food Delivery`, `Utilities & Bill Pay`, `Digital Subscriptions`, `Healthcare & Pharmacy`, `Entertainment & Gaming`) |
| `merchant_tier` | `VARCHAR(20)` | `CHECK` | Size tier (`Enterprise` 5%, `Mid-Market` 20%, `Small Business` 75%) |
| `region` | `VARCHAR(40)` | `NOT NULL` | Merchant operating region |
| `onboarding_date` | `DATE` | `NOT NULL` | Merchant activation date |
| `mdr_rate_pct` | `NUMERIC(5,3)` | `CHECK (0 < x <= 10)` | Contracted Merchant Discount Rate (%) |
| `settlement_cycle_days` | `SMALLINT` | `CHECK (1..7)` | Payout settlement delay in days (`T+1`, `T+2`, `T+3`) |
| `gateway_version` | `VARCHAR(20)` | `NOT NULL` | Integrated PayPulse SDK version (`v3.2 Modern`, `v2.8 Standard`, `v1.9 Legacy`) |
| `is_active` | `BOOLEAN` | `NOT NULL` | Merchant active status |

### Table 3: `payment_methods` (7 rows)
| Column | PostgreSQL Type | Constraints | Description |
|---|---|---|---|
| `payment_method_id` | `SMALLINT` | `PRIMARY KEY` | Surrogate ID (`1`–`7`) |
| `method_code` | `VARCHAR(30)` | `NOT NULL UNIQUE` | Canonical code (`INSTANT_RAIL`, `CREDIT_CARD`, `DEBIT_CARD`, `DIGITAL_WALLET`, `NET_BANKING`, `BNPL`, `ACH_DIRECT`) |
| `method_name` | `VARCHAR(50)` | `NOT NULL UNIQUE` | Display name (`Instant Rail (RTP/UPI)`, `Credit Card`, `Debit Card`, `Digital Wallet`, `Net Banking`, `BNPL`, `ACH Direct Debit`) |
| `rail_category` | `VARCHAR(30)` | `NOT NULL` | Underlying rail class (`Real-Time Account`, `Card Network`, `Stored Value`, `Bank Redirect`, `Credit Line`, `Batch Bank`) |
| `processing_fee_pct` | `NUMERIC(5,3)` | `CHECK (>=0)` | Variable network/acquirer processing cost (%) |
| `fixed_fee_usd` | `NUMERIC(6,2)` | `CHECK (>=0)` | Per-transaction fixed processing cost (USD) |
| `supports_instant_settlement` | `BOOLEAN` | `NOT NULL` | Indicates real-time clearing eligibility |
| `requires_3ds_or_otp` | `BOOLEAN` | `NOT NULL` | Indicates strong customer authentication step |

### Table 4: `transactions` (150,000 cleaned rows)
| Column | PostgreSQL Type | Constraints | Description |
|---|---|---|---|
| `transaction_id` | `VARCHAR(20)` | `PRIMARY KEY` | Unique transaction identifier (`TXN-00000001` – `TXN-00150000`) |
| `transaction_reference_id` | `VARCHAR(32)` | `NOT NULL UNIQUE` | External idempotency/gateway reference (`PAYP-YYYYMMDD-XXXXXXXX`) |
| `customer_id` | `VARCHAR(16)` | `FK -> customers` | Paying customer |
| `merchant_id` | `VARCHAR(16)` | `FK -> merchants` | Receiving merchant |
| `payment_method_id` | `SMALLINT` | `FK -> payment_methods` | Selected payment rail |
| `transaction_timestamp` | `TIMESTAMP` | `NOT NULL` | Final processing timestamp (`2025-12-01 00:00:00` – `2026-11-30 23:59:59`) |
| `amount` | `NUMERIC(12,2)` | `CHECK (> 0)` | Transaction amount in USD |
| `currency` | `CHAR(3)` | `DEFAULT 'USD'` | ISO 4217 currency code |
| `status` | `VARCHAR(20)` | `CHECK` | Final status (`SUCCESS`, `FAILED`, `REVERSED`, `PENDING`) |
| `failure_reason` | `VARCHAR(60)` | `CHECK (conditional)` | Decline/reversal reason (`NULL` for `SUCCESS`/`PENDING`; required for `FAILED`/`REVERSED`) |
| `channel` | `VARCHAR(30)` | `NOT NULL` | Checkout surface (`Mobile App (iOS)`, `Mobile App (Android)`, `Web Checkout`, `POS Terminal`, `API / Recurring`) |
| `device_type` | `VARCHAR(25)` | `NOT NULL` | Client hardware/runtime (`iOS`, `Android`, `Desktop Web`, `Mobile Web`, `POS Hardware`, `Server API`) |
| `gateway_provider` | `VARCHAR(30)` | `NOT NULL` | Upstream processor (`PayPulse Core`, `ApexGate`, `VaultPay`, `SwiftClear`) |
| `processing_fee_usd` | `NUMERIC(10,2)` | `CHECK (>= 0)` | Assessed processing cost on settled (`SUCCESS`) transactions (`$0.00` otherwise) |
| `attempt_count` | `SMALLINT` | `CHECK (>= 1)` | Total gateway authorization attempts logged for this transaction |
| `is_synthetic` | `BOOLEAN` | `DEFAULT TRUE` | Explicit flag confirming synthetic provenance |

### Table 5: `payment_attempts` (189,102 rows)
| Column | PostgreSQL Type | Constraints | Description |
|---|---|---|---|
| `attempt_id` | `VARCHAR(24)` | `PRIMARY KEY` | Unique gateway attempt log ID |
| `transaction_id` | `VARCHAR(20)` | `FK -> transactions` | Parent transaction |
| `attempt_number` | `SMALLINT` | `UNIQUE(txn, num)` | 1-based sequential attempt index |
| `attempt_timestamp` | `TIMESTAMP` | `NOT NULL` | Attempt execution timestamp |
| `gateway_provider` | `VARCHAR(30)` | `NOT NULL` | Routed gateway provider |
| `gateway_latency_ms` | `INTEGER` | `CHECK (> 0)` | Round-trip gateway response latency in milliseconds |
| `attempt_status` | `VARCHAR(20)` | `CHECK` | Attempt outcome (`APPROVED`, `DECLINED`, `TIMEOUT`, `ERROR`, `PENDING`) |
| `failure_reason` | `VARCHAR(60)` | `NULL` | Specific decline/error code for non-approved attempts |
| `http_status_code` | `SMALLINT` | `NOT NULL` | Upstream HTTP response code (`200`, `202`, `402`, `502`, `504`) |

### Table 6: `refunds` (5,423 rows)
| Column | PostgreSQL Type | Constraints | Description |
|---|---|---|---|
| `refund_id` | `VARCHAR(20)` | `PRIMARY KEY` | Unique refund identifier |
| `transaction_id` | `VARCHAR(20)` | `FK -> transactions` | Parent `SUCCESS` transaction |
| `refund_amount` | `NUMERIC(12,2)` | `CHECK (> 0)` | Refunded amount in USD (≤ original transaction amount) |
| `refund_type` | `VARCHAR(15)` | `CHECK` | `FULL` or `PARTIAL` |
| `refund_reason` | `VARCHAR(50)` | `NOT NULL` | `Customer Return`, `Order Cancelled`, `Duplicate Charge`, `Service Not Delivered`, `Partial Adjustment`, `Merchant Billing Error` |
| `refund_status` | `VARCHAR(20)` | `CHECK` | `PROCESSED`, `PENDING`, or `FAILED` |
| `initiated_at` | `TIMESTAMP` | `NOT NULL` | Refund request timestamp |
| `completed_at` | `TIMESTAMP` | `CHECK (>= init)` | Settlement completion timestamp (`NULL` if not yet `PROCESSED`) |

### Table 7: `transaction_status_history` (435,238 rows)
| Column | PostgreSQL Type | Constraints | Description |
|---|---|---|---|
| `history_id` | `BIGINT` | `PRIMARY KEY` | Monotonic audit event ID |
| `transaction_id` | `VARCHAR(20)` | `FK -> transactions` | Parent transaction |
| `previous_status` | `VARCHAR(25)` | `NULL` | Prior lifecycle state (`NULL` on `INITIATED`) |
| `new_status` | `VARCHAR(25)` | `NOT NULL` | Transitioned state (`INITIATED`, `AUTHORIZED`, `SUCCESS`, `FAILED`, `REVERSED`, `PENDING`, `REFUNDED`) |
| `changed_at` | `TIMESTAMP` | `NOT NULL` | State transition timestamp |
| `changed_by` | `VARCHAR(40)` | `NOT NULL` | System microservice (`Checkout API`, `Auth Engine`, `Gateway Router`, `Settlement Service`, `Reversal Worker`, `Refund Processor`) |
| `notes` | `VARCHAR(160)` | `NULL` | Human-readable transition audit note |

---

## 2. Raw Data Quality Remediation Log (`src/etl_pipeline.py`)

| Raw Defect Class | Raw Volume Detected | Remediation Rule |
|---|---:|---|
| Exact duplicate transactions | 1,200 | Dropped keeping first normalized record |
| Near-duplicate webhook retries (`transaction_reference_id`) | 320 | Deduplicated preferring canonical `TXN-00*` over `TXN-DUP*` |
| Invalid amounts (`<= $0` or `$9,999,999.99` sentinel) | 180 | Quarantined & excluded from financial facts |
| Out-of-window future timestamps (`2027-*`) | 85 | Excluded clock-skew records outside `2025-12-01` – `2026-11-30` |
| Status / channel whitespace & casing inconsistencies | 1,469 / 987 | Standardized via `TRIM()` + canonical mapping |
| Missing `channel` / `device_type` | 520 / 610 | Contextually imputed from paired device/channel attribute (preserving valid TPV) |
| Missing `failure_reason` on `FAILED` txns | 420 | Recovered from terminal `payment_attempts` record (fallback `'Unspecified Gateway Decline'`) |
| Duplicate refunds / inverted refund timestamps | 60 / 95 | Deduplicated on `refund_id` and repaired swapped `completed_at < initiated_at` pairs |

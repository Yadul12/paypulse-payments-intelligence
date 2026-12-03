# PayPulse – Relational Entity-Relationship (ER) Diagram

![PayPulse 7-Table ER Diagram](diagrams/er_diagram.png)

## Mermaid ER Schema (PostgreSQL 16)

```mermaid
erDiagram
    customers ||--o{ transactions : "initiates"
    merchants ||--o{ transactions : "accepts"
    payment_methods ||--o{ transactions : "processes_via"
    transactions ||--|{ payment_attempts : "logs_retries"
    transactions ||--o| refunds : "may_refund"
    transactions ||--|{ transaction_status_history : "audits_transitions"

    customers {
        varchar customer_id PK
        varchar full_name
        varchar email UK
        varchar region
        varchar customer_segment
        varchar kyc_tier
        varchar acquisition_channel
        date signup_date
        boolean is_active
        varchar risk_tier
    }

    merchants {
        varchar merchant_id PK
        varchar merchant_name
        varchar merchant_category
        varchar merchant_tier
        varchar region
        date onboarding_date
        numeric mdr_rate_pct
        smallint settlement_cycle_days
        varchar gateway_version
        boolean is_active
    }

    payment_methods {
        smallint payment_method_id PK
        varchar method_code UK
        varchar method_name UK
        varchar rail_category
        numeric processing_fee_pct
        numeric fixed_fee_usd
        boolean supports_instant_settlement
        boolean requires_3ds_or_otp
    }

    transactions {
        varchar transaction_id PK
        varchar transaction_reference_id UK
        varchar customer_id FK
        varchar merchant_id FK
        smallint payment_method_id FK
        timestamp transaction_timestamp
        numeric amount
        char currency
        varchar status
        varchar failure_reason
        varchar channel
        varchar device_type
        varchar gateway_provider
        numeric processing_fee_usd
        smallint attempt_count
        boolean is_synthetic
    }

    payment_attempts {
        varchar attempt_id PK
        varchar transaction_id FK
        smallint attempt_number
        timestamp attempt_timestamp
        varchar gateway_provider
        integer gateway_latency_ms
        varchar attempt_status
        varchar failure_reason
        smallint http_status_code
    }

    refunds {
        varchar refund_id PK
        varchar transaction_id FK
        numeric refund_amount
        varchar refund_type
        varchar refund_reason
        varchar refund_status
        timestamp initiated_at
        timestamp completed_at
    }

    transaction_status_history {
        bigint history_id PK
        varchar transaction_id FK
        varchar previous_status
        varchar new_status
        timestamp changed_at
        varchar changed_by
        varchar notes
    }
```

## Key Indexing & Integrity Strategy (`sql/01_schema.sql`)

- **Uniqueness & Idempotency**: `transactions.transaction_reference_id` carries a `UNIQUE` index preventing duplicate webhook/checkout double-charges; `payment_attempts(transaction_id, attempt_number)` enforces strict sequential retry numbering.
- **Domain Integrity Constraints**: `CHECK (amount > 0)`, `CHECK (status IN ('SUCCESS','FAILED','REVERSED','PENDING'))`, conditional `chk_failure_reason_presence` enforcing failure reason presence on `FAILED`/`REVERSED` rows and `NULL` on `SUCCESS`/`PENDING` rows, and `chk_refund_timeline` ensuring `completed_at >= initiated_at`.
- **Composite Analytical Indexes**: `idx_txn_status_ts`, `idx_txn_customer_ts`, `idx_txn_merchant_status`, `idx_txn_pm_status`, `idx_txn_gateway_ts`, plus partial index `idx_txn_failure_reason WHERE failure_reason IS NOT NULL` keep all 57 analytical and interview queries executing in milliseconds.

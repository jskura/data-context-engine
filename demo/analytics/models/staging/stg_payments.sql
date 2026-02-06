{{
  config(
    materialized='view',
    tags=['staging', 'payments', 'finance'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'finance'
    }
  )
}}

/*
Staging model for payments.

Purpose:
  - Clean and standardize payment transaction data
  - Add status flags for payment lifecycle
  - Standardize payment method names

Lineage:
  - Depends on: demo_raw.payments (source)
  - Used by: fct_revenue
*/

with source as (
    select * from {{ source('demo_raw', 'payments') }}
),

transformed as (
    select
        -- Primary key
        payment_id,

        -- Foreign keys
        order_id,
        customer_id,

        -- Financial
        amount,
        currency,

        -- Payment details
        payment_method,
        status,

        -- Derived: Status flags
        case when status = 'captured' then true else false end as is_successful,
        case when status = 'failed' then true else false end as is_failed,
        case when status in ('refunded', 'chargeback') then true else false end as is_refunded,

        -- Dates
        payment_date,
        payment_timestamp,

        -- Processor details
        processor,
        processor_transaction_id,

        -- Card info (last 4 only, not PII)
        card_last_four,
        card_brand,

        -- Failure info
        failure_reason,

        -- Timestamps
        created_at,

        -- Metadata
        current_timestamp() as _dbt_loaded_at

    from source
    where payment_id is not null
)

select * from transformed

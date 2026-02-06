{{
  config(
    materialized='view',
    tags=['staging', 'subscriptions', 'finance'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'subscription'
    }
  )
}}

/*
Staging model for subscriptions.

Purpose:
  - Clean and standardize subscription data
  - Add subscription lifecycle flags
  - Calculate subscription age metrics
  - Normalize MRR/ARR values

Lineage:
  - Depends on: demo_raw.subscriptions (source)
  - Used by: int_customer_lifetime, dim_customers, fct_mrr, fct_churn, fct_customer_ltv
*/

with source as (
    select * from {{ source('demo_raw', 'subscriptions') }}
),

transformed as (
    select
        -- Primary key
        subscription_id,

        -- Foreign keys
        customer_id,

        -- Plan details
        plan_id,
        plan_name,
        plan_type,

        -- Revenue metrics
        mrr,
        arr,
        quantity,
        unit_price,
        currency,

        -- Status
        status,

        -- Derived: Status flags
        case when status = 'active' then true else false end as is_active,
        case when status in ('cancelled', 'churned') then true else false end as is_churned,
        case when status = 'trial' then true else false end as is_trial,

        -- Trial dates
        trial_start_date,
        trial_end_date,

        -- Subscription lifecycle dates
        start_date,
        end_date,
        cancelled_date,
        cancellation_reason,
        renewal_date,

        -- Derived: Subscription age
        date_diff(current_date(), start_date, day) as subscription_age_days,
        date_diff(current_date(), start_date, month) as subscription_age_months,

        -- Timestamps
        created_at,
        updated_at,

        -- Metadata
        current_timestamp() as _dbt_loaded_at

    from source
    where subscription_id is not null
)

select * from transformed

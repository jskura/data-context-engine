{{
  config(
    materialized='view',
    tags=['staging', 'subscription', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'subscription'
    }
  )
}}

/*
Staging model for subscription plan definitions.

Purpose:
  - Clean and standardize plan data
  - Enable subscription pricing analysis

Lineage:
  - Depends on: demo_raw.raw_plans (source)
  - Used by: int_subscription_mrr, fct_mrr
*/

with source as (
    select * from {{ source('demo_raw', 'raw_plans') }}
),

transformed as (
    select
        -- Primary key
        plan_id,

        -- Plan details
        name as plan_name,
        price_monthly,
        price_annual,
        features as features_json,
        is_active,

        -- Derived: Plan tier
        case
            when plan_id like 'ultimate%' then 'ultimate'
            when plan_id like 'enterprise%' then 'enterprise'
            when plan_id like 'professional%' then 'professional'
            when plan_id like 'starter%' then 'starter'
            when plan_id like 'legacy%' then 'legacy'
            else 'other'
        end as plan_tier,

        -- Derived: Billing type
        case
            when plan_id like '%_annual' then 'annual'
            when plan_id like '%_monthly' then 'monthly'
            else 'other'
        end as billing_type,

        -- Derived: Effective monthly price (for comparison)
        coalesce(
            price_monthly,
            price_annual / 12
        ) as effective_monthly_price,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where plan_id is not null
)

select * from transformed

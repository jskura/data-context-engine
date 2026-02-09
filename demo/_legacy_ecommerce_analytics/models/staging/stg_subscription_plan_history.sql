{{
  config(
    materialized='view',
    tags=['staging', 'subscription', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'subscription',
      'source_table': 'xref_sub_plan',
      'naming_note': 'Source table uses abbreviated naming (xref_sub_plan = subscription plan)'
    }
  )
}}

/*
Staging model for subscription plan history.

Purpose:
  - Track subscription plan changes over time
  - Enable upgrade/downgrade analysis

Lineage:
  - Depends on: demo_raw.xref_sub_plan (source with abbreviated naming)
  - Used by: int_subscription_mrr, fct_churn
*/

with source as (
    select * from {{ source('demo_raw', 'xref_sub_plan') }}
),

transformed as (
    select
        -- Composite key
        subscription_id,
        plan_id,

        -- Validity period
        effective_from,
        effective_to,

        -- Derived: Is current plan
        effective_to is null as is_current_plan,

        -- Change details
        change_reason,

        -- Derived: Is upgrade
        change_reason = 'upgrade' as is_upgrade,

        -- Derived: Is downgrade
        change_reason = 'downgrade' as is_downgrade,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where subscription_id is not null
      and plan_id is not null
)

select * from transformed

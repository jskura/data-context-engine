{{
  config(
    materialized='view',
    tags=['staging', 'subscription', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'subscription',
      'source_table': 'tbl_sub_evt',
      'naming_note': 'Source table uses abbreviated naming convention'
    }
  )
}}

/*
Staging model for subscription events.

Purpose:
  - Clean and standardize subscription event data from non-obvious source table (tbl_sub_evt)
  - Add derived fields for churn analysis
  - Apply consistent naming conventions

Lineage:
  - Depends on: demo_raw.tbl_sub_evt (source with abbreviated naming)
  - Used by: int_customer_health, fct_churn
*/

with source as (
    select * from {{ source('demo_raw', 'tbl_sub_evt') }}
),

transformed as (
    select
        -- Primary key
        event_id,

        -- Foreign key
        subscription_id,

        -- Event details
        event_type,
        event_timestamp,
        reason as event_reason,

        -- Derived: Event category
        case
            when event_type in ('created', 'activated') then 'activation'
            when event_type in ('paused', 'resumed') then 'pause'
            when event_type in ('upgraded', 'downgraded') then 'plan_change'
            when event_type in ('cancelled', 'expired') then 'churn'
            else 'other'
        end as event_category,

        -- Derived: Is negative event (churn signals)
        case
            when event_type in ('paused', 'cancelled', 'expired', 'downgraded') then true
            else false
        end as is_negative_event,

        -- Derived: Is churn event
        case
            when event_type in ('cancelled', 'expired') then true
            else false
        end as is_churn_event,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where event_id is not null
)

select * from transformed

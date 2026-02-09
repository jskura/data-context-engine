{{
  config(
    materialized='view',
    tags=['staging', 'support', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'support'
    }
  )
}}

/*
Staging model for support tickets.

Purpose:
  - Clean and standardize support ticket data
  - Add derived fields for support analysis
  - Calculate resolution metrics

Lineage:
  - Depends on: demo_raw.raw_tickets (source)
  - Used by: int_customer_health, fct_customer_ltv
*/

with source as (
    select * from {{ source('demo_raw', 'raw_tickets') }}
),

transformed as (
    select
        -- Primary key
        ticket_id,

        -- Foreign key
        customer_id,

        -- Ticket details
        subject,
        category,
        priority,
        status,

        -- Satisfaction
        satisfaction_rating,

        -- Derived: Satisfaction category
        case
            when satisfaction_rating >= 4 then 'satisfied'
            when satisfaction_rating >= 3 then 'neutral'
            when satisfaction_rating >= 1 then 'unsatisfied'
            else 'no_rating'
        end as satisfaction_category,

        -- Derived: Is churn indicator (cancellation tickets)
        case
            when category = 'cancellation' then true
            else false
        end as is_churn_indicator,

        -- Derived: Priority score (for aggregation)
        case
            when priority = 'urgent' then 4
            when priority = 'high' then 3
            when priority = 'medium' then 2
            when priority = 'low' then 1
            else 0
        end as priority_score,

        -- Timestamps
        created_at,
        resolved_at,

        -- Derived: Resolution time in hours
        case
            when resolved_at is not null then
                timestamp_diff(resolved_at, created_at, hour)
            else null
        end as resolution_hours,

        -- Derived: Is resolved
        case
            when status in ('resolved', 'closed') then true
            else false
        end as is_resolved,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where ticket_id is not null
)

select * from transformed

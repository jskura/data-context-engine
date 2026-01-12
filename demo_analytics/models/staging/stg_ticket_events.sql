{{
  config(
    materialized='view',
    tags=['staging', 'support', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'support',
      'source_table': 'tbl_ticket_ev',
      'naming_note': 'Source table uses abbreviated naming convention'
    }
  )
}}

/*
Staging model for ticket events.

Purpose:
  - Clean and standardize ticket event data from non-obvious source (tbl_ticket_ev)
  - Track ticket lifecycle for resolution analysis

Lineage:
  - Depends on: demo_raw.tbl_ticket_ev (source with abbreviated naming)
  - Used by: int_customer_health
*/

with source as (
    select * from {{ source('demo_raw', 'tbl_ticket_ev') }}
),

transformed as (
    select
        -- Primary key
        event_id,

        -- Foreign key
        ticket_id,

        -- Event details
        event_type,
        event_timestamp,
        agent_id,
        notes,

        -- Derived: Event category
        case
            when event_type in ('created', 'assigned') then 'intake'
            when event_type in ('updated', 'escalated') then 'in_progress'
            when event_type in ('resolved', 'closed') then 'resolution'
            when event_type = 'reopened' then 'reopen'
            else 'other'
        end as event_category,

        -- Derived: Is resolution event
        event_type in ('resolved', 'closed') as is_resolution_event,

        -- Derived: Is escalation event
        event_type = 'escalated' as is_escalation,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where event_id is not null
)

select * from transformed

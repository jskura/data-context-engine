{{
  config(
    materialized='view',
    tags=['staging', 'customer', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'customer',
      'source_table': 'xref_cust_seg',
      'naming_note': 'Source table uses abbreviated naming (xref_cust_seg = customer segment)'
    }
  )
}}

/*
Staging model for customer-segment mappings.

Purpose:
  - Clean customer-segment bridge data from non-obvious source (xref_cust_seg)
  - Include ML confidence scores for segment assignments

Lineage:
  - Depends on: demo_raw.xref_cust_seg (source with abbreviated naming)
  - Used by: dim_customers, int_customer_health
*/

with source as (
    select * from {{ source('demo_raw', 'xref_cust_seg') }}
),

transformed as (
    select
        -- Composite key
        customer_id,
        segment_id,

        -- Assignment details
        assigned_at,
        confidence_score,

        -- Derived: Confidence category
        case
            when confidence_score >= 0.9 then 'high'
            when confidence_score >= 0.7 then 'medium'
            else 'low'
        end as confidence_category,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where customer_id is not null
      and segment_id is not null
)

select * from transformed

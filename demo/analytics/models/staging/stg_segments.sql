{{
  config(
    materialized='view',
    tags=['staging', 'customer', 'lookup', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'customer',
      'table_type': 'lookup'
    }
  )
}}

/*
Staging model for customer segment definitions.

Purpose:
  - Clean and standardize segment lookup data
  - Enable customer segmentation analysis

Lineage:
  - Depends on: demo_raw.lkp_segments (source)
  - Used by: dim_customers, int_customer_health
*/

with source as (
    select * from {{ source('demo_raw', 'lkp_segments') }}
),

transformed as (
    select
        -- Primary key
        segment_id,

        -- Segment details
        segment_name,
        description as segment_description,
        criteria as segment_criteria_json,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where segment_id is not null
)

select * from transformed

{{
  config(
    materialized='view',
    tags=['staging', 'product', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'product',
      'source_table': 'xref_p2c',
      'naming_note': 'Source table uses abbreviated naming (xref_p2c = product to category)'
    }
  )
}}

/*
Staging model for product-category mappings.

Purpose:
  - Clean product-category bridge data from non-obvious source (xref_p2c)
  - Enable product categorization analysis

Lineage:
  - Depends on: demo_raw.xref_p2c (source with abbreviated naming)
  - Used by: int_product_category, dim_products
*/

with source as (
    select * from {{ source('demo_raw', 'xref_p2c') }}
),

transformed as (
    select
        -- Composite key
        product_id,
        category_id,

        -- Relationship type
        is_primary,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where product_id is not null
      and category_id is not null
)

select * from transformed

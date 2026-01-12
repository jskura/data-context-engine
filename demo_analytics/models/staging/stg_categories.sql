{{
  config(
    materialized='view',
    tags=['staging', 'product', 'lookup', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'product',
      'table_type': 'lookup'
    }
  )
}}

/*
Staging model for product category hierarchy.

Purpose:
  - Clean and standardize category lookup data
  - Enable hierarchical category analysis

Lineage:
  - Depends on: demo_raw.lkp_categories (source)
  - Used by: int_product_category, dim_products
*/

with source as (
    select * from {{ source('demo_raw', 'lkp_categories') }}
),

transformed as (
    select
        -- Primary key
        category_id,

        -- Category details
        name as category_name,
        parent_category_id,
        level as category_level,

        -- Derived: Level name
        case
            when level = 1 then 'top_level'
            when level = 2 then 'mid_level'
            when level = 3 then 'leaf_level'
            else 'unknown'
        end as category_level_name,

        -- Derived: Is leaf category
        level = 3 as is_leaf_category,

        -- Derived: Is root category
        parent_category_id is null as is_root_category,

        -- Metadata
        _loaded_at,
        current_timestamp() as _dbt_loaded_at

    from source
    where category_id is not null
)

select * from transformed

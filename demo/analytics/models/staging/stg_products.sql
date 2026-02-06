{{
  config(
    materialized='view',
    tags=['staging', 'products'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'product'
    }
  )
}}

/*
Staging model for products.

Purpose:
  - Clean and standardize product catalog data
  - Add price tier classification
  - Calculate margin metrics
  - Add availability status

Lineage:
  - Depends on: demo_raw.products (source)
  - Used by: dim_products, fct_orders
*/

with source as (
    select * from {{ source('demo_raw', 'products') }}
),

transformed as (
    select
        -- Primary key
        product_id,

        -- Product attributes
        product_name,
        description,

        -- Category hierarchy
        category_id,
        category_name,
        subcategory_name,
        brand,

        -- Pricing
        price,
        cost,
        price - coalesce(cost, 0) as margin,
        case
            when price > 0 then (price - coalesce(cost, 0)) / price * 100
            else 0
        end as margin_percent,

        -- Derived: Price tier
        case
            when price >= 500 then 'premium'
            when price >= 100 then 'standard'
            else 'budget'
        end as price_tier,

        -- Physical attributes
        weight_kg,

        -- Status flags
        is_active,
        is_digital,
        case
            when is_active then 'Available'
            else 'Unavailable'
        end as availability_status,

        -- Dates
        launch_date,
        date_diff(current_date(), launch_date, day) as days_since_launch,

        -- Timestamps
        created_at,
        updated_at,

        -- Metadata
        current_timestamp() as _dbt_loaded_at

    from source
    where product_id is not null
)

select * from transformed

{{
  config(
    materialized='table',
    schema='marts',
    tags=['core', 'dimension', 'product'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'product'
    }
  )
}}

/*
Product Dimension Table

Purpose:
  - Central product dimension with all attributes
  - Contains pricing and margin information
  - Includes categorization and classification
  - Supports dimensional modeling for analytics

Lineage:
  - Depends on: stg_products
  - Used by: fct_orders, Dashboard reporting
*/

with products as (
    select * from {{ ref('stg_products') }}
),

final as (
    select
        -- Surrogate key
        {{ dbt_utils.generate_surrogate_key(['product_id']) }} as product_key,

        -- Natural key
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
        margin,
        margin_percent,
        price_tier,

        -- Physical attributes
        weight_kg,

        -- Status
        is_active,
        is_digital,
        availability_status,

        -- Dates
        launch_date,
        days_since_launch,

        -- Metadata
        current_timestamp() as dbt_updated_at

    from products
)

select * from final

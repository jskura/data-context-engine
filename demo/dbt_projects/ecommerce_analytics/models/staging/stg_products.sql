{{
    config(
        materialized='view',
        description='Staged product catalog with calculated margins and categorization'
    )
}}

/*
    Staging model for product data.

    Purpose:
    - Standardize product information
    - Calculate profit margins
    - Determine product status

    Grain: One row per product
*/

with source as (
    select * from {{ source('raw', 'products') }}
),

staged as (
    select
        -- Primary key
        product_id,

        -- Product identification
        sku,
        product_name,
        description as product_description,

        -- Categorization
        category,
        subcategory,
        brand,

        -- Physical attributes
        weight_kg,

        -- Pricing
        unit_price as current_price,
        cost_price as unit_cost,

        -- Calculated margins
        unit_price - cost_price as gross_profit,
        case
            when unit_price > 0 then round((unit_price - cost_price) / unit_price * 100, 2)
            else 0
        end as gross_margin_pct,

        -- Status
        is_active,
        case
            when is_active = true then 'Active'
            else 'Discontinued'
        end as product_status,

        -- Price tier
        case
            when unit_price < 50 then 'Budget'
            when unit_price < 150 then 'Standard'
            when unit_price < 300 then 'Premium'
            else 'Luxury'
        end as price_tier,

        -- Timestamps
        created_at as product_created_at,
        updated_at as product_updated_at

    from source
)

select * from staged

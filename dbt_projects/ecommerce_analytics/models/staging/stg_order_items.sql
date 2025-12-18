{{
    config(
        materialized='view',
        description='Staged order line items with calculated totals'
    )
}}

/*
    Staging model for order line items.

    Purpose:
    - Standardize order item data
    - Calculate line-level metrics

    Grain: One row per order line item
*/

with source as (
    select * from {{ source('raw', 'order_items') }}
),

staged as (
    select
        -- Primary key
        order_item_id,

        -- Foreign keys
        order_id,
        product_id,

        -- Quantity and pricing
        quantity,
        unit_price,
        discount_amount as item_discount,

        -- Calculated fields
        quantity * unit_price as gross_line_total,
        (quantity * unit_price) - coalesce(discount_amount, 0) as net_line_total,

        -- Discount analysis
        case
            when discount_amount > 0 then true
            else false
        end as has_item_discount,
        case
            when quantity * unit_price > 0
            then round(discount_amount / (quantity * unit_price) * 100, 2)
            else 0
        end as item_discount_pct

    from source
)

select * from staged

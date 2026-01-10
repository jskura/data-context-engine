{{
  config(
    materialized='view',
    tags=['staging', 'orders'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'orders'
    }
  )
}}

/*
Staging model for order line items.

Purpose:
  - Clean and standardize order item data
  - Calculate line-level discounts and totals
  - Link orders to products

Lineage:
  - Depends on: demo_raw.order_items (source)
  - Used by: fct_orders
*/

with source as (
    select * from {{ source('demo_raw', 'order_items') }}
),

transformed as (
    select
        -- Primary key
        item_id,

        -- Foreign keys
        order_id,
        product_id,

        -- Quantity and pricing
        quantity,
        unit_price,
        line_total,

        -- Discounts
        discount_percent,
        line_total * (coalesce(discount_percent, 0) / 100) as discount_amount,
        line_total * (1 - coalesce(discount_percent, 0) / 100) as net_line_total,

        -- Timestamps
        created_at,

        -- Metadata
        current_timestamp() as _dbt_loaded_at

    from source
    where item_id is not null
)

select * from transformed

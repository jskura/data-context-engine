{{
    config(
        materialized='ephemeral',
        description='Order items enriched with product and order information'
    )
}}

/*
    Intermediate model: Enriched Order Items

    Joins order items with product and order data to create a denormalized
    view of each purchase at the line item level.

    Grain: One row per order line item
*/

with order_items as (
    select * from {{ ref('stg_order_items') }}
),

orders as (
    select * from {{ ref('stg_orders') }}
),

products as (
    select * from {{ ref('stg_products') }}
),

enriched as (
    select
        -- Order item keys
        oi.order_item_id,
        oi.order_id,
        oi.product_id,

        -- Order context
        o.customer_id,
        o.order_date,
        o.order_status,
        o.order_status_category,

        -- Product context
        p.product_name,
        p.category as product_category,
        p.subcategory as product_subcategory,
        p.brand as product_brand,
        p.price_tier,
        p.unit_cost,
        p.gross_margin_pct as product_margin_pct,

        -- Item metrics
        oi.quantity,
        oi.unit_price,
        oi.item_discount,
        oi.gross_line_total,
        oi.net_line_total,

        -- Calculate item-level COGS and profit
        oi.quantity * p.unit_cost as line_cogs,
        oi.net_line_total - (oi.quantity * p.unit_cost) as line_profit,

        -- Item margin
        case
            when oi.net_line_total > 0
            then round((oi.net_line_total - (oi.quantity * p.unit_cost)) / oi.net_line_total * 100, 2)
            else 0
        end as line_margin_pct

    from order_items oi
    inner join orders o on oi.order_id = o.order_id
    inner join products p on oi.product_id = p.product_id
)

select * from enriched

{{
  config(
    materialized='ephemeral',
    tags=['intermediate', 'finance']
  )
}}

/*
Intermediate model: Daily Revenue Aggregations

Purpose:
  - Aggregate orders by day
  - Calculate daily revenue metrics
  - Break down revenue by channel
  - Track promotional usage

Lineage:
  - Depends on: stg_orders
  - Used by: fct_revenue
*/

with orders as (
    select * from {{ ref('stg_orders') }}
    -- Only include orders that contribute to revenue
    where status in ('delivered', 'shipped', 'processing')
),

daily_aggregations as (
    select
        order_date as revenue_date,

        -- Order counts
        count(distinct order_id) as order_count,
        count(distinct customer_id) as unique_customers,

        -- Revenue metrics
        sum(net_amount) as gross_revenue,
        sum(discount_amount) as total_discounts,
        sum(tax_amount) as total_tax,
        sum(shipping_amount) as total_shipping,

        -- Channel breakdown
        sum(case when channel = 'web' then net_amount else 0 end) as web_revenue,
        sum(case when channel = 'mobile_app' then net_amount else 0 end) as mobile_revenue,
        sum(case when channel = 'in_store' then net_amount else 0 end) as store_revenue,
        sum(case when channel in ('phone', 'partner') then net_amount else 0 end) as other_revenue,

        -- Average metrics
        avg(net_amount) as avg_order_value,

        -- Promo usage
        count(case when has_promo then 1 end) as orders_with_promo

    from orders
    group by 1
)

select * from daily_aggregations

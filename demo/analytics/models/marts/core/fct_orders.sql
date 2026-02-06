{{
  config(
    materialized='table',
    schema='marts',
    tags=['core', 'fact', 'orders'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'orders'
    }
  )
}}

/*
Orders Fact Table

Purpose:
  - Central orders fact table for analytics
  - Contains order transactions with dimension keys
  - Includes order items aggregation
  - Supports star schema reporting

Lineage:
  - Depends on: stg_orders, stg_order_items, dim_customers, dim_dates
  - Used by: Revenue reporting, customer analytics

Grain: One row per order
*/

with orders as (
    select * from {{ ref('stg_orders') }}
),

order_items as (
    select
        order_id,
        count(*) as item_count,
        sum(quantity) as total_quantity
    from {{ ref('stg_order_items') }}
    group by 1
),

customers as (
    select customer_key, customer_id
    from {{ ref('dim_customers') }}
),

final as (
    select
        -- Surrogate key
        {{ dbt_utils.generate_surrogate_key(['o.order_id']) }} as order_key,

        -- Natural key
        o.order_id,

        -- Dimension keys
        c.customer_key,
        o.customer_id,
        cast(format_date('%Y%m%d', o.order_date) as int64) as order_date_key,

        -- Dates
        o.order_date,
        o.order_timestamp,

        -- Measures
        o.total_amount,
        o.discount_amount,
        o.tax_amount,
        o.shipping_amount,
        o.net_amount,

        -- Line item aggregates
        coalesce(oi.item_count, 0) as item_count,
        coalesce(oi.total_quantity, 0) as total_quantity,

        -- Order attributes
        o.status,
        o.is_completed,
        o.is_cancelled,
        o.is_refunded,
        o.payment_method,
        o.shipping_method,
        o.channel,
        o.has_promo,
        o.promo_code,

        -- Metadata
        current_timestamp() as dbt_updated_at

    from orders o
    left join order_items oi on o.order_id = oi.order_id
    left join customers c on o.customer_id = c.customer_id
)

select * from final

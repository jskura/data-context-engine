{{
    config(
        materialized='table',
        description='Order fact table with all order-level metrics',
        tags=['core', 'fact'],
        partition_by={
            'field': 'order_date',
            'data_type': 'date',
            'granularity': 'month'
        },
        cluster_by=['customer_id', 'order_status']
    )
}}

/*
    Fact: Orders

    Comprehensive order fact table with financial metrics and dimensions.

    **Business Use Cases**:
    - Revenue reporting
    - Order fulfillment analysis
    - Customer purchase patterns
    - Financial reconciliation

    Grain: One row per order
*/

with orders as (
    select * from {{ ref('stg_orders') }}
),

order_items as (
    select * from {{ ref('int_order_items_enriched') }}
),

payments as (
    select * from {{ ref('stg_payments') }}
),

order_item_summary as (
    select
        order_id,
        count(distinct product_id) as unique_products,
        count(*) as total_line_items,
        sum(quantity) as total_items,
        sum(line_cogs) as total_cogs,
        sum(line_profit) as gross_profit
    from order_items
    group by 1
),

payment_summary as (
    select
        order_id,
        count(*) as payment_attempts,
        sum(case when is_successful then payment_amount else 0 end) as amount_paid,
        max(case when is_successful then payment_date end) as payment_date,
        max(case when is_successful then payment_method end) as successful_payment_method
    from payments
    group by 1
),

customers as (
    select customer_id, customer_key
    from {{ ref('dim_customers') }}
),

final as (
    select
        -- Keys
        {{ dbt_utils.generate_surrogate_key(['o.order_id']) }} as order_key,
        o.order_id,
        c.customer_key,
        o.customer_id,

        -- Date dimensions
        o.order_date,
        o.order_year,
        o.order_month,
        o.order_quarter,
        o.order_day_of_week,
        o.order_day_name,

        -- Order status
        o.order_status,
        o.order_status_category,
        o.is_completed,
        o.is_cancelled,

        -- Shipping and payment
        o.payment_method,
        o.shipping_method,
        pay.successful_payment_method,
        pay.payment_date,

        -- Order composition
        coalesce(oi.unique_products, 0) as unique_products,
        coalesce(oi.total_line_items, 0) as total_line_items,
        coalesce(oi.total_items, 0) as total_items,

        -- Financial metrics
        o.subtotal,
        o.tax_amount,
        o.shipping_amount,
        o.discount_amount,
        o.total_amount,
        o.discount_pct,
        o.has_discount,

        -- Profitability
        coalesce(oi.total_cogs, 0) as total_cogs,
        coalesce(oi.gross_profit, 0) as gross_profit,
        case
            when o.total_amount > 0
            then round(coalesce(oi.gross_profit, 0) / o.total_amount * 100, 2)
            else 0
        end as gross_margin_pct,

        -- Payment metrics
        coalesce(pay.payment_attempts, 0) as payment_attempts,
        coalesce(pay.amount_paid, 0) as amount_paid,

        -- Order flags
        o.total_amount >= {{ var('high_value_customer_threshold') }} as is_high_value_order,
        oi.unique_products > 1 as is_multi_product_order,

        -- Timestamps
        o.order_timestamp,
        o.order_created_at,
        o.order_updated_at,
        current_timestamp() as dbt_updated_at

    from orders o
    left join order_item_summary oi on o.order_id = oi.order_id
    left join payment_summary pay on o.order_id = pay.order_id
    left join customers c on o.customer_id = c.customer_id
)

select * from final

{{
    config(
        materialized='ephemeral',
        description='Customer orders aggregated for lifetime value calculations'
    )
}}

/*
    Intermediate model: Customer Order Summary

    Aggregates order data at the customer level to calculate
    lifetime value metrics and purchase behavior.

    Grain: One row per customer
*/

with orders as (
    select * from {{ ref('stg_orders') }}
    where is_completed = true  -- Only count delivered orders
),

order_items as (
    select * from {{ ref('int_order_items_enriched') }}
    where order_status = 'delivered'
),

customer_orders as (
    select
        customer_id,

        -- Order counts
        count(distinct order_id) as total_orders,
        count(distinct case when order_date >= date_sub(current_date(), interval 365 day) then order_id end) as orders_last_12_months,
        count(distinct case when order_date >= date_sub(current_date(), interval 90 day) then order_id end) as orders_last_90_days,

        -- Revenue metrics
        sum(total_amount) as lifetime_revenue,
        avg(total_amount) as avg_order_value,
        max(total_amount) as max_order_value,
        min(total_amount) as min_order_value,

        -- Date metrics
        min(order_date) as first_order_date,
        max(order_date) as last_order_date,
        date_diff(max(order_date), min(order_date), day) as customer_tenure_days,
        date_diff(current_date(), max(order_date), day) as days_since_last_order

    from orders
    group by 1
),

customer_items as (
    select
        customer_id,

        -- Item-level metrics
        count(distinct product_id) as unique_products_purchased,
        sum(quantity) as total_items_purchased,
        sum(line_profit) as lifetime_profit

    from order_items
    group by 1
),

final as (
    select
        co.*,
        ci.unique_products_purchased,
        ci.total_items_purchased,
        ci.lifetime_profit,

        -- Derived metrics
        case
            when co.total_orders > 0 then ci.lifetime_profit / co.total_orders
            else 0
        end as avg_profit_per_order,

        case
            when co.total_orders > 1 then co.customer_tenure_days / (co.total_orders - 1)
            else null
        end as avg_days_between_orders

    from customer_orders co
    left join customer_items ci on co.customer_id = ci.customer_id
)

select * from final

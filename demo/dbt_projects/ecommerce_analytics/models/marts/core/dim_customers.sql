{{
    config(
        materialized='table',
        description='Customer dimension table with lifetime value metrics and segmentation',
        tags=['core', 'dimension']
    )
}}

/*
    Dimension: Customers

    Comprehensive customer dimension combining demographic data with
    behavioral metrics and business segmentation.

    **Business Use Cases**:
    - Customer segmentation for marketing
    - Lifetime value analysis
    - Churn prediction
    - Personalization

    Grain: One row per customer
*/

with customers as (
    select * from {{ ref('stg_customers') }}
),

customer_orders as (
    select * from {{ ref('int_customer_orders') }}
),

final as (
    select
        -- Surrogate key
        {{ dbt_utils.generate_surrogate_key(['c.customer_id']) }} as customer_key,

        -- Natural key
        c.customer_id,

        -- Customer attributes
        c.email,
        c.first_name,
        c.last_name,
        c.full_name,
        c.phone,
        c.city,
        c.state,
        c.country,
        c.location,
        c.customer_age,
        c.preferred_language,
        c.marketing_opt_in,
        c.is_active,

        -- Signup info
        c.signup_date,
        c.customer_created_at,

        -- Order metrics (with null handling for customers without orders)
        coalesce(co.total_orders, 0) as total_orders,
        coalesce(co.orders_last_12_months, 0) as orders_last_12_months,
        coalesce(co.lifetime_revenue, 0) as lifetime_revenue,
        coalesce(co.lifetime_profit, 0) as lifetime_profit,
        co.avg_order_value,
        co.first_order_date,
        co.last_order_date,
        coalesce(co.days_since_last_order, 999) as days_since_last_order,
        coalesce(co.unique_products_purchased, 0) as unique_products_purchased,

        -- Customer lifetime value tier
        case
            when coalesce(co.lifetime_revenue, 0) >= {{ var('high_value_customer_threshold') }} then 'High Value'
            when coalesce(co.lifetime_revenue, 0) >= 250 then 'Medium Value'
            when coalesce(co.lifetime_revenue, 0) > 0 then 'Low Value'
            else 'No Purchases'
        end as customer_value_tier,

        -- Purchase frequency segment
        case
            when coalesce(co.total_orders, 0) = 0 then 'Never Purchased'
            when co.total_orders = 1 then 'One-Time Buyer'
            when co.total_orders <= 3 then 'Occasional Buyer'
            when co.total_orders <= 10 then 'Regular Buyer'
            else 'Loyal Customer'
        end as purchase_frequency_segment,

        -- Recency segment
        case
            when coalesce(co.days_since_last_order, 999) <= 30 then 'Active'
            when co.days_since_last_order <= 90 then 'At Risk'
            when co.days_since_last_order <= 180 then 'Lapsed'
            else 'Dormant'
        end as recency_segment,

        -- Churn flag
        coalesce(co.days_since_last_order, 999) > {{ var('churn_days_threshold') }} as is_churned,

        -- Has ever purchased
        coalesce(co.total_orders, 0) > 0 as has_purchased,

        -- Metadata
        current_timestamp() as dbt_updated_at

    from customers c
    left join customer_orders co on c.customer_id = co.customer_id
)

select * from final

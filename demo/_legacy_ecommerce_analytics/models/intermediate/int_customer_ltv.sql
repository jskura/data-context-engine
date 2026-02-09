{{
  config(
    materialized='table',
    tags=['intermediate', 'finance', 'ltv', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'intermediate',
      'domain': 'finance',
      'description': 'Customer lifetime value calculation aggregating all revenue sources'
    }
  )
}}

/*
Intermediate model: Customer Lifetime Value Calculation

Purpose:
  - Calculate total LTV from all revenue sources (orders + subscriptions)
  - Aggregate metrics for LTV analysis
  - This is the CORRECT LTV calculation (vs deprecated dm_ltv_calc_v2)

Path Demonstration:
  - This model is 3-4 hops from raw tables
  - Business term "Customer Lifetime Value" → this model → stg models → raw tables

Lineage:
  - Depends on: stg_orders, stg_subscriptions, stg_payments
  - Used by: dim_customers, fct_customer_ltv
*/

with orders as (
    select * from {{ ref('stg_orders') }}
),

subscriptions as (
    select * from {{ ref('stg_subscriptions') }}
),

payments as (
    select * from {{ ref('stg_payments') }}
),

-- Order-based revenue
order_revenue as (
    select
        customer_id,
        sum(case when status = 'completed' then total_amount else 0 end) as order_ltv,
        count(distinct order_id) as order_count,
        min(order_date) as first_order_date,
        max(order_date) as last_order_date
    from orders
    group by customer_id
),

-- Subscription-based revenue (from payments linked to subscriptions)
subscription_revenue as (
    select
        s.customer_id,
        sum(p.amount) as subscription_ltv,
        count(distinct s.subscription_id) as subscription_count,
        sum(case when s.is_active then s.mrr else 0 end) as current_mrr
    from subscriptions s
    left join payments p on s.subscription_id = p.subscription_id
    where p.status = 'success' or p.status is null
    group by s.customer_id
),

-- Combine all revenue sources
combined as (
    select
        coalesce(o.customer_id, s.customer_id) as customer_id,

        -- Total LTV (orders + subscriptions)
        coalesce(o.order_ltv, 0) + coalesce(s.subscription_ltv, 0) as total_ltv,

        -- Component breakdown
        coalesce(o.order_ltv, 0) as order_ltv,
        coalesce(s.subscription_ltv, 0) as subscription_ltv,

        -- Activity metrics
        coalesce(o.order_count, 0) as lifetime_order_count,
        coalesce(s.subscription_count, 0) as lifetime_subscription_count,

        -- Subscription revenue
        coalesce(s.current_mrr, 0) as current_mrr,
        coalesce(s.current_mrr, 0) * 12 as projected_annual_value,

        -- Lifecycle dates
        o.first_order_date,
        o.last_order_date,

        -- LTV tier classification
        case
            when coalesce(o.order_ltv, 0) + coalesce(s.subscription_ltv, 0) >= 10000 then 'platinum'
            when coalesce(o.order_ltv, 0) + coalesce(s.subscription_ltv, 0) >= 5000 then 'gold'
            when coalesce(o.order_ltv, 0) + coalesce(s.subscription_ltv, 0) >= 1000 then 'silver'
            when coalesce(o.order_ltv, 0) + coalesce(s.subscription_ltv, 0) > 0 then 'bronze'
            else 'none'
        end as ltv_tier,

        -- Revenue source type
        case
            when coalesce(o.order_ltv, 0) > 0 and coalesce(s.subscription_ltv, 0) > 0 then 'hybrid'
            when coalesce(s.subscription_ltv, 0) > 0 then 'subscription_only'
            when coalesce(o.order_ltv, 0) > 0 then 'order_only'
            else 'none'
        end as revenue_source_type

    from order_revenue o
    full outer join subscription_revenue s on o.customer_id = s.customer_id
)

select
    *,
    current_timestamp() as _dbt_loaded_at
from combined

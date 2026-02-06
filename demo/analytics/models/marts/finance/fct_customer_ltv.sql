{{
  config(
    materialized='table',
    schema='marts_finance',
    tags=['finance', 'fact', 'ltv'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'finance'
    }
  )
}}

/*
Customer Lifetime Value Fact Table

Purpose:
  - Calculate CLV for each customer
  - Combine transaction and subscription revenue
  - Tier customers by lifetime value
  - Support LTV-based segmentation and targeting

Lineage:
  - Depends on: int_customer_orders, int_customer_lifetime, stg_customers
  - Used by: Customer analytics, marketing segmentation

Grain: One row per customer
*/

with customer_orders as (
    select * from {{ ref('int_customer_orders') }}
),

customer_subscriptions as (
    select * from {{ ref('int_customer_lifetime') }}
),

customers as (
    select * from {{ ref('stg_customers') }}
),

ltv_calculation as (
    select
        c.customer_id,
        c.segment,
        c.region,
        c.signup_date,

        -- Transaction-based metrics
        coalesce(co.total_spend, 0) as historical_spend,
        coalesce(co.total_orders, 0) as total_orders,

        -- Subscription-based metrics
        coalesce(cs.current_mrr, 0) as current_mrr,

        -- Projected subscription value (24 month average lifetime assumption)
        coalesce(cs.current_mrr, 0) * 24 as projected_subscription_value,

        -- Combined LTV
        coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) as customer_lifetime_value,

        -- LTV Tier classification
        case
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 50000 then 'Platinum'
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 10000 then 'Gold'
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 1000 then 'Silver'
            else 'Bronze'
        end as ltv_tier,

        -- Tenure metrics
        date_diff(current_date(), c.signup_date, month) as tenure_months,

        -- Average monthly value
        safe_divide(
            coalesce(co.total_spend, 0),
            greatest(date_diff(current_date(), c.signup_date, month), 1)
        ) as avg_monthly_spend,

        -- Metadata
        current_timestamp() as dbt_updated_at

    from customers c
    left join customer_orders co on c.customer_id = co.customer_id
    left join customer_subscriptions cs on c.customer_id = cs.customer_id
)

select * from ltv_calculation

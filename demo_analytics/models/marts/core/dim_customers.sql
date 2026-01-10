{{
  config(
    materialized='table',
    schema='marts',
    tags=['core', 'dimension', 'customer'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'customer',
      'contains_pii': true
    }
  )
}}

/*
Customer Dimension Table

Purpose:
  - Central customer dimension with all relevant attributes
  - Combines customer profile with order and subscription metrics
  - Calculates Customer Lifetime Value (CLV)
  - Supports dimensional modeling for analytics

Lineage:
  - Depends on: stg_customers, int_customer_orders, int_customer_lifetime
  - Used by: Dashboard reporting, NL2SQL queries

Business Logic:
  - CLV = Historical Spend + (Current MRR * 24 months projected)
  - LTV Tiers: Platinum ($50K+), Gold ($10K+), Silver ($1K+), Bronze (rest)
*/

with customers as (
    select * from {{ ref('stg_customers') }}
),

customer_orders as (
    select * from {{ ref('int_customer_orders') }}
),

customer_subscriptions as (
    select * from {{ ref('int_customer_lifetime') }}
),

final as (
    select
        -- Surrogate key
        {{ dbt_utils.generate_surrogate_key(['c.customer_id']) }} as customer_key,

        -- Natural key
        c.customer_id,

        -- Customer attributes (PII)
        c.email,
        c.full_name,

        -- Geographic dimensions
        c.region,
        c.country,

        -- Business dimensions
        c.segment,
        c.industry,
        c.company_name,
        c.company_size,
        c.customer_tier,

        -- Acquisition
        c.lead_source,
        c.is_active,
        c.is_referred,

        -- Order metrics
        coalesce(co.total_orders, 0) as total_orders,
        coalesce(co.total_spend, 0) as total_spend,
        co.first_order_date,
        co.last_order_date,
        coalesce(co.avg_order_value, 0) as avg_order_value,

        -- Subscription metrics
        coalesce(cs.total_subscriptions, 0) as total_subscriptions,
        coalesce(cs.active_subscriptions, 0) as active_subscriptions,
        coalesce(cs.current_mrr, 0) as current_mrr,
        coalesce(cs.current_arr, 0) as current_arr,
        cs.first_subscription_date,

        -- Customer Lifetime Value
        -- Formula: Historical spend + Projected subscription revenue (24 months)
        coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) as customer_lifetime_value,

        -- LTV Tier classification
        case
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 50000 then 'Platinum'
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 10000 then 'Gold'
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 1000 then 'Silver'
            else 'Bronze'
        end as ltv_tier,

        -- Dates
        c.signup_date,
        c.created_at,
        c.updated_at,
        current_timestamp() as dbt_updated_at

    from customers c
    left join customer_orders co on c.customer_id = co.customer_id
    left join customer_subscriptions cs on c.customer_id = cs.customer_id
)

select * from final

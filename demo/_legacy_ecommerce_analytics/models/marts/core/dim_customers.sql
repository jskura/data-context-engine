{{
  config(
    materialized='table',
    schema='marts',
    tags=['core', 'dimension', 'customer', 'complex_demo'],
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
  - Calculates Customer Lifetime Value (CLV) using int_customer_ltv
  - Includes customer health score for churn prediction
  - Supports dimensional modeling for analytics

Path Demonstration:
  - "Best customers" → glossary → dim_customers → int_customer_ltv → staging → raw
  - "Churn risk" → glossary → dim_customers → int_customer_health → (multiple staging) → raw

Lineage:
  - Depends on: stg_customers, int_customer_orders, int_customer_lifetime,
                int_customer_ltv, int_customer_health, stg_customer_segments, stg_segments
  - Used by: Dashboard reporting, NL2SQL queries

Business Logic:
  - CLV = Order LTV + Subscription LTV (from int_customer_ltv)
  - LTV Tiers: Platinum ($50K+), Gold ($10K+), Silver ($1K+), Bronze (rest)
  - Health Score: 0-100 scale combining NPS, support, subscription signals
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

-- New: Enhanced LTV from int_customer_ltv
customer_ltv as (
    select * from {{ ref('int_customer_ltv') }}
),

-- New: Health score from int_customer_health
customer_health as (
    select * from {{ ref('int_customer_health') }}
),

-- New: Segment info from bridge table
customer_segments as (
    select
        cs.customer_id,
        cs.segment_id,
        cs.confidence_score as segment_confidence,
        s.segment_name as ml_segment_name
    from {{ ref('stg_customer_segments') }} cs
    left join {{ ref('stg_segments') }} s on cs.segment_id = s.segment_id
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

        -- ML-based segment (from bridge table)
        cseg.ml_segment_name,
        cseg.segment_confidence,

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

        -- Enhanced Customer Lifetime Value (from int_customer_ltv)
        coalesce(ltv.total_ltv, 0) as customer_lifetime_value,
        coalesce(ltv.order_ltv, 0) as order_lifetime_value,
        coalesce(ltv.subscription_ltv, 0) as subscription_lifetime_value,
        ltv.ltv_tier,
        ltv.revenue_source_type,

        -- Customer Health Score (from int_customer_health)
        coalesce(ch.health_score, 50) as health_score,
        coalesce(ch.churn_risk_level, 'unknown') as churn_risk_level,
        ch.latest_nps_score,
        ch.latest_nps_category,
        coalesce(ch.ticket_count_90d, 0) as ticket_count_90d,
        coalesce(ch.is_detractor, false) as is_nps_detractor,

        -- Derived: Is churned flag (combining multiple signals)
        case
            when ch.churn_risk_level = 'churned' then true
            when cs.churned_subscriptions > 0 and cs.active_subscriptions = 0 then true
            else false
        end as is_churned,

        -- Dates
        c.signup_date,
        c.created_at,
        c.updated_at,
        current_timestamp() as dbt_updated_at

    from customers c
    left join customer_orders co on c.customer_id = co.customer_id
    left join customer_subscriptions cs on c.customer_id = cs.customer_id
    left join customer_ltv ltv on c.customer_id = ltv.customer_id
    left join customer_health ch on c.customer_id = ch.customer_id
    left join customer_segments cseg on c.customer_id = cseg.customer_id
)

select * from final

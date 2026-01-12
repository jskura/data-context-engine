{{
  config(
    materialized='table',
    tags=['marts', 'finance', 'mrr', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'finance',
      'description': 'Monthly Recurring Revenue fact table for SaaS metrics'
    }
  )
}}

/*
Mart model: MRR Fact Table

Purpose:
  - Provide MRR metrics for SaaS revenue analysis
  - Enable cohort analysis and trend tracking
  - Support executive dashboard reporting

Path Demonstration:
  - "MRR" or "Monthly Recurring Revenue" queries should find this table
  - Traversal: glossary term → metric_mrr → fct_mrr → int_subscription_mrr → ...

Lineage:
  - Depends on: int_subscription_mrr, stg_customers
  - Used by: Executive dashboards, Revenue reporting
*/

with subscription_mrr as (
    select * from {{ ref('int_subscription_mrr') }}
),

customers as (
    select * from {{ ref('stg_customers') }}
),

-- Aggregate MRR by customer
customer_mrr as (
    select
        sm.customer_id,
        c.segment as customer_segment,
        c.region as customer_region,
        c.country as customer_country,

        -- Subscription counts
        count(sm.subscription_id) as subscription_count,
        sum(case when sm.is_active then 1 else 0 end) as active_subscriptions,
        sum(case when sm.is_churned then 1 else 0 end) as churned_subscriptions,

        -- MRR metrics
        sum(case when sm.is_active then sm.current_mrr else 0 end) as total_mrr,
        sum(case when sm.is_active then sm.current_arr else 0 end) as total_arr,

        -- Plan distribution
        sum(case when sm.is_active and sm.current_plan_tier = 'enterprise' then sm.current_mrr else 0 end) as enterprise_mrr,
        sum(case when sm.is_active and sm.current_plan_tier = 'professional' then sm.current_mrr else 0 end) as professional_mrr,
        sum(case when sm.is_active and sm.current_plan_tier = 'starter' then sm.current_mrr else 0 end) as starter_mrr,

        -- Expansion metrics
        sum(sm.upgrade_count) as total_upgrades,
        sum(sm.downgrade_count) as total_downgrades,
        sum(sm.net_expansion) as net_expansion,

        -- Churned revenue
        sum(case when sm.is_churned then sm.current_mrr else 0 end) as churned_mrr

    from subscription_mrr sm
    left join customers c on sm.customer_id = c.customer_id
    group by
        sm.customer_id,
        c.segment,
        c.region,
        c.country
),

-- Add calculated metrics
final as (
    select
        customer_id,
        customer_segment,
        customer_region,
        customer_country,

        -- Subscription counts
        subscription_count,
        active_subscriptions,
        churned_subscriptions,

        -- Revenue metrics
        total_mrr,
        total_arr,
        enterprise_mrr,
        professional_mrr,
        starter_mrr,

        -- Derived: Avg MRR per subscription
        round(total_mrr / nullif(active_subscriptions, 0), 2) as avg_mrr_per_subscription,

        -- Expansion metrics
        total_upgrades,
        total_downgrades,
        net_expansion,

        -- Health indicators
        churned_mrr,
        case
            when churned_subscriptions > 0 and active_subscriptions = 0 then 'fully_churned'
            when churned_subscriptions > 0 then 'partial_churn'
            when net_expansion > 0 then 'expanding'
            when net_expansion < 0 then 'contracting'
            else 'stable'
        end as revenue_health,

        -- MRR segment
        case
            when total_mrr >= 1000 then 'enterprise'
            when total_mrr >= 500 then 'growth'
            when total_mrr >= 100 then 'standard'
            else 'starter'
        end as mrr_segment

    from customer_mrr
)

select
    *,
    current_timestamp() as _dbt_loaded_at
from final

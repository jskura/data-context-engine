{{
  config(
    materialized='table',
    tags=['intermediate', 'subscription', 'finance', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'intermediate',
      'domain': 'subscription',
      'description': 'Subscription MRR calculation with plan history'
    }
  )
}}

/*
Intermediate model: Subscription MRR

Purpose:
  - Calculate current and historical MRR by subscription
  - Track plan changes impact on revenue
  - Enable revenue analysis by cohort

Path Demonstration:
  - "Revenue" → metric_mrr → fct_revenue → int_subscription_mrr →
    (stg_subscriptions, stg_plans, stg_subscription_plan_history) → raw tables

Lineage:
  - Depends on: stg_subscriptions, stg_plans, stg_subscription_plan_history
  - Used by: fct_revenue, fct_mrr
*/

with subscriptions as (
    select * from {{ ref('stg_subscriptions') }}
),

plans as (
    select * from {{ ref('stg_plans') }}
),

plan_history as (
    select * from {{ ref('stg_subscription_plan_history') }}
),

-- Current plan for each subscription
current_plans as (
    select
        ph.subscription_id,
        ph.plan_id,
        p.plan_name,
        p.plan_tier,
        p.billing_type,
        p.effective_monthly_price,
        ph.effective_from
    from plan_history ph
    inner join plans p on ph.plan_id = p.plan_id
    where ph.is_current_plan = true
),

-- Plan change history summary
plan_changes as (
    select
        subscription_id,
        sum(case when is_upgrade then 1 else 0 end) as upgrade_count,
        sum(case when is_downgrade then 1 else 0 end) as downgrade_count,
        count(*) - 1 as total_plan_changes  -- Subtract 1 for initial
    from plan_history
    group by subscription_id
),

-- Final subscription MRR calculation
final as (
    select
        s.subscription_id,
        s.customer_id,

        -- Current plan info
        cp.plan_id as current_plan_id,
        cp.plan_name as current_plan_name,
        cp.plan_tier as current_plan_tier,
        cp.billing_type as current_billing_type,

        -- MRR from subscription
        s.mrr as current_mrr,
        s.arr as current_arr,
        s.quantity,

        -- Plan pricing
        cp.effective_monthly_price as plan_monthly_price,

        -- Subscription status
        s.status,
        s.is_active,
        s.is_churned,

        -- Dates
        s.start_date,
        s.cancelled_date,
        cp.effective_from as current_plan_since,

        -- Plan change metrics
        coalesce(pc.upgrade_count, 0) as upgrade_count,
        coalesce(pc.downgrade_count, 0) as downgrade_count,
        coalesce(pc.total_plan_changes, 0) as total_plan_changes,

        -- Derived: Net expansion
        coalesce(pc.upgrade_count, 0) - coalesce(pc.downgrade_count, 0) as net_expansion,

        -- MRR category
        case
            when s.mrr >= 500 then 'enterprise'
            when s.mrr >= 100 then 'mid_market'
            when s.mrr >= 30 then 'smb'
            else 'starter'
        end as mrr_segment

    from subscriptions s
    left join current_plans cp on s.subscription_id = cp.subscription_id
    left join plan_changes pc on s.subscription_id = pc.subscription_id
)

select
    *,
    current_timestamp() as _dbt_loaded_at
from final

{{
  config(
    materialized='ephemeral',
    tags=['intermediate', 'subscriptions']
  )
}}

/*
Intermediate model: Customer Subscription Summary

Purpose:
  - Aggregate subscription metrics at the customer level
  - Calculate current MRR/ARR per customer
  - Track churn events
  - Compute subscription tenure

Lineage:
  - Depends on: stg_subscriptions
  - Used by: dim_customers, fct_customer_ltv, fct_churn
*/

with subscriptions as (
    select * from {{ ref('stg_subscriptions') }}
),

customer_subscription_summary as (
    select
        customer_id,

        -- Subscription counts
        count(*) as total_subscriptions,
        sum(case when is_active then 1 else 0 end) as active_subscriptions,
        sum(case when is_churned then 1 else 0 end) as churned_subscriptions,

        -- Revenue metrics
        sum(case when is_active then mrr else 0 end) as current_mrr,
        sum(case when is_active then arr else 0 end) as current_arr,
        sum(case when is_churned then arr else 0 end) as churned_arr,

        -- Lifecycle dates
        min(start_date) as first_subscription_date,
        max(case when is_churned then cancelled_date end) as most_recent_churn_date,

        -- Tenure
        avg(subscription_age_months) as avg_subscription_age_months

    from subscriptions
    group by 1
)

select * from customer_subscription_summary

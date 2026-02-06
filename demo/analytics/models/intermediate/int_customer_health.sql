{{
  config(
    materialized='table',
    tags=['intermediate', 'customer', 'health', 'churn', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'intermediate',
      'domain': 'customer',
      'description': 'Customer health score combining NPS, support, and subscription signals'
    }
  )
}}

/*
Intermediate model: Customer Health Score

Purpose:
  - Calculate customer health combining multiple signals
  - Track churn risk indicators
  - Enable proactive customer success interventions

Path Demonstration:
  - This model demonstrates 5+ hop traversal for churn analysis
  - "Churn" → metric_churn → dim_customers → int_customer_health →
    (stg_nps, stg_tickets, stg_subscriptions, stg_subscription_events) → raw tables

Lineage:
  - Depends on: stg_nps_responses, stg_tickets, stg_subscriptions, stg_subscription_events
  - Used by: dim_customers, fct_churn
*/

with nps as (
    select * from {{ ref('stg_nps_responses') }}
),

tickets as (
    select * from {{ ref('stg_tickets') }}
),

subscriptions as (
    select * from {{ ref('stg_subscriptions') }}
),

subscription_events as (
    select * from {{ ref('stg_subscription_events') }}
),

-- Latest NPS per customer
nps_latest as (
    select
        customer_id,
        nps_score,
        nps_category,
        is_detractor,
        row_number() over (partition by customer_id order by survey_date desc) as rn
    from nps
),

nps_summary as (
    select
        customer_id,
        nps_score as latest_nps_score,
        nps_category as latest_nps_category,
        is_detractor as is_latest_detractor
    from nps_latest
    where rn = 1
),

-- Ticket stats (last 90 days)
ticket_stats as (
    select
        customer_id,
        count(*) as ticket_count_90d,
        sum(case when is_churn_indicator then 1 else 0 end) as cancellation_tickets,
        avg(satisfaction_rating) as avg_satisfaction,
        avg(priority_score) as avg_priority_score,
        sum(case when not is_resolved then 1 else 0 end) as open_ticket_count
    from tickets
    where created_at >= timestamp_sub(current_timestamp(), interval 90 day)
    group by customer_id
),

-- Subscription status
subscription_status as (
    select
        customer_id,
        max(case when is_active then 1 else 0 end) as has_active_subscription,
        max(case when is_churned then 1 else 0 end) as has_churned_subscription,
        sum(case when is_active then mrr else 0 end) as active_mrr
    from subscriptions
    group by customer_id
),

-- Recent negative events (from subscription events)
negative_events as (
    select
        s.customer_id,
        count(case when se.is_negative_event then 1 end) as negative_event_count_90d,
        max(case when se.is_churn_event then 1 else 0 end) as has_recent_churn_event
    from subscriptions s
    left join subscription_events se on s.subscription_id = se.subscription_id
    where se.event_timestamp >= timestamp_sub(current_timestamp(), interval 90 day)
    group by s.customer_id
),

-- Combine all signals
combined as (
    select
        coalesce(n.customer_id, t.customer_id, s.customer_id) as customer_id,

        -- NPS signals
        n.latest_nps_score,
        n.latest_nps_category,
        coalesce(n.is_latest_detractor, false) as is_detractor,

        -- Support signals
        coalesce(t.ticket_count_90d, 0) as ticket_count_90d,
        coalesce(t.cancellation_tickets, 0) as cancellation_tickets,
        t.avg_satisfaction,
        coalesce(t.open_ticket_count, 0) as open_ticket_count,

        -- Subscription signals
        coalesce(s.has_active_subscription, 0) as has_active_subscription,
        coalesce(s.has_churned_subscription, 0) as has_churned_subscription,
        coalesce(s.active_mrr, 0) as active_mrr,

        -- Event signals
        coalesce(e.negative_event_count_90d, 0) as negative_event_count_90d,
        coalesce(e.has_recent_churn_event, 0) as has_recent_churn_event,

        -- Health Score Calculation (0-100)
        -- Higher is healthier
        round(
            -- NPS component (30%)
            (coalesce(n.latest_nps_score, 5) / 10.0 * 30) +

            -- Support satisfaction (25%)
            (coalesce(t.avg_satisfaction, 3) / 5.0 * 25) +

            -- Low ticket volume bonus (15%)
            (case
                when coalesce(t.ticket_count_90d, 0) = 0 then 15
                when coalesce(t.ticket_count_90d, 0) <= 2 then 10
                when coalesce(t.ticket_count_90d, 0) <= 5 then 5
                else 0
            end) +

            -- Active subscription bonus (20%)
            (coalesce(s.has_active_subscription, 0) * 20) +

            -- No negative events bonus (10%)
            (case when coalesce(e.negative_event_count_90d, 0) = 0 then 10 else 0 end)
        , 2) as health_score,

        -- Churn risk level
        case
            when coalesce(e.has_recent_churn_event, 0) = 1 then 'churned'
            when coalesce(t.cancellation_tickets, 0) > 0 then 'high'
            when coalesce(n.is_latest_detractor, false) then 'high'
            when coalesce(e.negative_event_count_90d, 0) >= 2 then 'medium'
            when coalesce(t.ticket_count_90d, 0) > 5 then 'medium'
            when coalesce(s.has_active_subscription, 0) = 0 then 'medium'
            else 'low'
        end as churn_risk_level

    from nps_summary n
    full outer join ticket_stats t on n.customer_id = t.customer_id
    full outer join subscription_status s on coalesce(n.customer_id, t.customer_id) = s.customer_id
    left join negative_events e on coalesce(n.customer_id, t.customer_id, s.customer_id) = e.customer_id
)

select
    *,
    current_timestamp() as _dbt_loaded_at
from combined
where customer_id is not null

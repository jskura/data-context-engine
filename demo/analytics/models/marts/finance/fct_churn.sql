{{
  config(
    materialized='table',
    schema='marts_finance',
    tags=['finance', 'fact', 'churn'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'finance'
    }
  )
}}

/*
Churn Analysis Fact Table

Purpose:
  - Cohort-based churn analysis
  - Calculate retention and churn rates
  - Track customer lifecycle by signup cohort
  - Support churn prediction and prevention

Lineage:
  - Depends on: stg_subscriptions
  - Used by: Churn dashboards, retention analysis

Grain: One row per cohort per month (cohort month x months since signup)
*/

with subscriptions as (
    select * from {{ ref('stg_subscriptions') }}
),

-- Create cohorts by subscription start month
monthly_cohort as (
    select
        date_trunc(start_date, month) as cohort_month,
        customer_id,
        min(start_date) as first_subscription_date
    from subscriptions
    group by 1, 2
),

-- Generate month spine for cohort analysis
month_spine as (
    select distinct date_trunc(start_date, month) as month_date
    from subscriptions
    union distinct
    select date_trunc(current_date(), month)
),

-- Track status for each cohort at each point in time
monthly_status as (
    select
        mc.cohort_month,
        mc.customer_id,
        ms.month_date,
        date_diff(ms.month_date, mc.cohort_month, month) as months_since_signup,

        -- Check if customer had active subscription in this month
        case
            when exists (
                select 1 from subscriptions s
                where s.customer_id = mc.customer_id
                  and s.is_active
                  and s.start_date <= ms.month_date
                  and (s.cancelled_date is null or s.cancelled_date > ms.month_date)
            ) then 'active'
            else 'churned'
        end as status

    from monthly_cohort mc
    cross join month_spine ms
    where ms.month_date >= mc.cohort_month
),

-- Aggregate to cohort level
churn_metrics as (
    select
        cohort_month,
        months_since_signup,

        -- Customer counts
        count(distinct customer_id) as cohort_size,
        count(distinct case when status = 'active' then customer_id end) as active_customers,
        count(distinct case when status = 'churned' then customer_id end) as churned_customers,

        -- Rates
        safe_divide(
            count(distinct case when status = 'active' then customer_id end),
            count(distinct customer_id)
        ) as retention_rate,

        safe_divide(
            count(distinct case when status = 'churned' then customer_id end),
            count(distinct customer_id)
        ) as churn_rate

    from monthly_status
    group by 1, 2
)

select
    cohort_month,
    months_since_signup,
    cohort_size,
    active_customers,
    churned_customers,
    retention_rate,
    churn_rate,
    1 - retention_rate as cumulative_churn_rate,
    current_timestamp() as dbt_updated_at

from churn_metrics
order by cohort_month, months_since_signup

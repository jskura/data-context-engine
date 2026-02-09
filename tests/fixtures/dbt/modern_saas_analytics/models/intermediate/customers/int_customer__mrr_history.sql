{{
  config(
    materialized='table',
    tags=['intermediate', 'customers']
  )
}}

/*
Intermediate: Customer MRR history (Type 2 SCD for MRR changes).

Grain: One row per customer per month
Purpose: Track MRR changes over time for cohort and retention analysis
*/

WITH subscriptions AS (
  SELECT * FROM {{ ref('stg_stripe__subscriptions') }}
),

-- Generate month spine
months AS (
  {{ dbt_utils.date_spine(
      datepart="month",
      start_date="cast('2023-01-01' as date)",
      end_date="cast('2026-12-31' as date)"
     )
  }}
),

-- Get subscription periods
subscription_periods AS (
  SELECT
    stripe_customer_id AS customer_id,
    subscription_id,
    plan_id,
    seat_count,

    -- Calculate MRR
    CASE
      WHEN plan_id LIKE '%monthly%' THEN 9.99 * seat_count
      WHEN plan_id LIKE '%annual%' THEN (99.99 * seat_count) / 12
      WHEN plan_id LIKE '%basic%' THEN 9.99 * seat_count
      WHEN plan_id LIKE '%pro%' THEN 29.99 * seat_count
      WHEN plan_id LIKE '%enterprise%' THEN 99.99 * seat_count
      ELSE 0
    END AS mrr_amount,

    DATE_TRUNC(CAST(period_start_date AS DATE), MONTH) AS start_month,
    COALESCE(DATE_TRUNC(CAST(period_end_date AS DATE), MONTH), DATE('2099-12-31')) AS end_month,
    is_active

  FROM subscriptions
),

-- Expand to monthly grain
customer_month_mrr AS (
  SELECT
    sp.customer_id,
    m.date_month AS month_date,
    SUM(sp.mrr_amount) AS mrr_amount,
    COUNT(DISTINCT sp.subscription_id) AS subscription_count,
    MAX(CASE WHEN sp.is_active THEN 1 ELSE 0 END) AS has_active_subscription

  FROM months m
  CROSS JOIN subscription_periods sp
  WHERE m.date_month >= sp.start_month
    AND m.date_month < sp.end_month
  GROUP BY sp.customer_id, m.date_month
)

SELECT * FROM customer_month_mrr

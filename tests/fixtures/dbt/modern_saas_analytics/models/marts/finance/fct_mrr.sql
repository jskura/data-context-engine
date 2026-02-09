{{
  config(
    materialized='table',
    tags=['mart', 'finance', 'fact']
  )
}}

/*
Fact: Monthly Recurring Revenue (MRR).

Grain: One row per customer per month
Purpose: Monthly recurring subscription revenue

THIS IS ANOTHER INTERPRETATION OF "REVENUE"
- MRR = Normalized monthly subscription value
- Key metric for SaaS financial health
- Sales team asks "monthly revenue" → defaults to this
- See also: fct_revenue (gross), fct_net_revenue, fct_arr, fct_revenue_recognition
*/

WITH mrr_history AS (
  SELECT * FROM {{ ref('int_customer__mrr_history') }}
),

customers AS (
  SELECT * FROM {{ ref('dim_customers') }}
),

final AS (
  SELECT
    -- Keys
    {{ dbt_utils.generate_surrogate_key(['m.customer_id', 'm.month_date']) }} AS mrr_key,
    m.customer_id,
    m.month_date,

    -- Join to customer dimension (point-in-time)
    c.customer_key,
    c.segment,
    c.plan_tier,

    -- MRR metrics
    m.mrr_amount,  -- Primary metric: monthly recurring revenue
    m.subscription_count,
    m.has_active_subscription,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM mrr_history m
  LEFT JOIN customers c
    ON m.customer_id = c.customer_id
    AND CAST(m.month_date AS DATE) >= CAST(c.valid_from AS DATE)
    AND CAST(m.month_date AS DATE) < COALESCE(CAST(c.valid_to AS DATE), DATE('2099-12-31'))  -- Point-in-time join
)

SELECT * FROM final

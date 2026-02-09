{{
  config(
    materialized='table',
    tags=['mart', 'customer_success', 'fact']
  )
}}

/*
Fact: Logo Churn Events.

Grain: One row per churn event
Purpose: Track customer churn events (logo churn = customer cancellation)

THIS DEMONSTRATES "CHURN" AMBIGUITY:
- Logo Churn = Customer count churn (this table)
- See also: fct_revenue_churn for revenue churn (different metric!)
- User Churn = Individual user churn (would be different table)
*/

WITH arr_movements AS (
  SELECT * FROM {{ ref('int_arr__movements') }}
),

customers AS (
  SELECT * FROM {{ ref('dim_customers') }}
),

-- Identify churn events (when customer goes to $0 MRR)
churn_events AS (
  SELECT
    customer_id,
    month_date AS churn_date,
    prior_arr AS churned_arr,
    movement_type

  FROM arr_movements
  WHERE movement_type = 'Churn'
),

final AS (
  SELECT
    -- Keys
    {{ dbt_utils.generate_surrogate_key(['ce.customer_id', 'ce.churn_date']) }} AS churn_key,
    ce.customer_id,
    ce.churn_date,

    -- Join to customer dimension (at time of churn)
    c.customer_key,
    c.segment AS segment_at_churn,
    c.plan_tier AS plan_at_churn,

    -- Churn metrics
    ce.churned_arr,

    -- Churn classification
    CASE
      WHEN ce.churned_arr < 1000 THEN 'Small'
      WHEN ce.churned_arr < 5000 THEN 'Medium'
      ELSE 'Large'
    END AS churn_size,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM churn_events ce
  LEFT JOIN customers c
    ON ce.customer_id = c.customer_id
    AND CAST(ce.churn_date AS DATE) >= CAST(c.valid_from AS DATE)
    AND CAST(ce.churn_date AS DATE) < COALESCE(CAST(c.valid_to AS DATE), DATE('2099-12-31'))
)

SELECT * FROM final

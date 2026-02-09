{{
  config(
    materialized='table',
    tags=['mart', 'customer_success', 'fact']
  )
}}

/*
Fact: Expansion/Upsell Events.

Grain: One row per expansion event
Purpose: Track expansion revenue from existing customers (upsells, add-ons)
*/

WITH arr_movements AS (
  SELECT * FROM {{ ref('int_arr__movements') }}
),

customers AS (
  SELECT * FROM {{ ref('dim_customers') }}
),

-- Identify expansion events
expansion_events AS (
  SELECT
    customer_id,
    month_date AS expansion_date,
    current_arr,
    prior_arr,
    arr_change AS expansion_arr,
    movement_type,
    arr_change_bucket

  FROM arr_movements
  WHERE movement_type = 'Expansion'
),

final AS (
  SELECT
    -- Keys
    {{ dbt_utils.generate_surrogate_key(['ee.customer_id', 'ee.expansion_date']) }} AS expansion_key,
    ee.customer_id,
    ee.expansion_date,

    -- Join to customer dimension
    c.customer_key,
    c.segment,
    c.plan_tier,

    -- Expansion metrics
    ee.expansion_arr,
    ee.prior_arr,
    ee.current_arr,

    -- Expansion percentage
    ROUND(ee.expansion_arr / ee.prior_arr, 4) AS expansion_rate,

    -- Expansion classification
    ee.arr_change_bucket,
    CASE
      WHEN ee.expansion_arr < 100 THEN 'Small'
      WHEN ee.expansion_arr < 500 THEN 'Medium'
      WHEN ee.expansion_arr < 1000 THEN 'Large'
      ELSE 'Very Large'
    END AS expansion_size,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM expansion_events ee
  LEFT JOIN customers c
    ON ee.customer_id = c.customer_id
    AND CAST(ee.expansion_date AS DATE) >= CAST(c.valid_from AS DATE)
    AND CAST(ee.expansion_date AS DATE) < COALESCE(CAST(c.valid_to AS DATE), DATE('2099-12-31'))
)

SELECT * FROM final

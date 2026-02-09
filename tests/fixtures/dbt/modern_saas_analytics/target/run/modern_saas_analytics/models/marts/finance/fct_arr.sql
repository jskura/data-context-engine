
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_arr`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Annual Recurring Revenue (ARR).

Grain: One row per customer per month
Purpose: Annualized recurring subscription revenue

THIS IS ANOTHER INTERPRETATION OF "REVENUE"
- ARR = MRR * 12
- Primary metric for Sales team performance
- Sales team asks "revenue" → defaults to this (not gross/net!)
- See also: fct_revenue (gross), fct_net_revenue, fct_mrr, fct_revenue_recognition
*/

WITH mrr_history AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__mrr_history`
),

arr_movements AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_arr__movements`
),

customers AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`dim_customers`
),

final AS (
  SELECT
    -- Keys
    to_hex(md5(cast(coalesce(cast(m.customer_id as string), '_dbt_utils_surrogate_key_null_') || '-' || coalesce(cast(m.month_date as string), '_dbt_utils_surrogate_key_null_') as string))) AS arr_key,
    m.customer_id,
    m.month_date,

    -- Join to customer dimension (point-in-time)
    c.customer_key,
    c.segment,
    c.plan_tier,

    -- ARR metrics
    m.mrr_amount * 12 AS arr_value,  -- Primary metric: annual recurring revenue
    m.mrr_amount,
    m.subscription_count,

    -- ARR movement classification (if available)
    am.movement_type,  -- New, Expansion, Contraction, Churn, Flat
    am.arr_change,
    am.arr_change_bucket,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM mrr_history m
  LEFT JOIN arr_movements am
    ON m.customer_id = am.customer_id
    AND m.month_date = am.month_date
  LEFT JOIN customers c
    ON m.customer_id = c.customer_id
    AND CAST(m.month_date AS DATE) >= CAST(c.valid_from AS DATE)
    AND CAST(m.month_date AS DATE) < COALESCE(CAST(c.valid_to AS DATE), DATE('2099-12-31'))
)

SELECT * FROM final
    );
  
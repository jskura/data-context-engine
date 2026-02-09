
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_customer_health`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Customer Health Scores.

Grain: One row per customer (current state)
Purpose: Customer health and churn risk assessment

Note: "customer" here means billing account, not user or organization
*/

WITH health_signals AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__health_signals`
),

customers AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`dim_customers`
  WHERE is_current = TRUE
),

final AS (
  SELECT
    -- Keys
    h.customer_id,
    c.customer_key,

    -- Customer attributes
    h.customer_name,
    h.segment,
    h.plan_tier,
    h.mrr_amount,
    h.is_active,

    -- Usage signals
    h.usage_last_30d,
    h.usage_prev_30d,
    h.active_days_last_30d,
    h.last_activity_date,
    h.days_since_last_activity,
    h.usage_trend_pct,

    -- Risk flags
    h.inactive_2_weeks,
    h.inactive_30_days,
    h.low_engagement,
    h.usage_declining,

    -- Health score (0-100)
    h.health_score,

    -- Risk category
    h.risk_category,  -- Healthy, Moderate, At Risk, Critical, Churned

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM health_signals h
  LEFT JOIN customers c ON h.customer_id = c.customer_id
)

SELECT * FROM final
    );
  
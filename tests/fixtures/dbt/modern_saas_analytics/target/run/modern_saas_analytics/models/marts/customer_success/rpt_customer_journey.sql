
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`rpt_customer_journey`
      
    
    

    
    OPTIONS()
    as (
      

/*
Report: Customer Journey (lifecycle view).

Grain: One row per customer with lifecycle metrics
Purpose: Comprehensive customer lifecycle analysis from acquisition to churn
*/

WITH customers AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`dim_customers`
  WHERE is_current = TRUE
),

cohorts AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_revenue__cohorts`
),

health AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`fct_customer_health`
),

-- Get churn date if churned
churned_customers AS (
  SELECT
    customer_id,
    churn_date,
    churned_arr
  FROM `jsk-dataplex-demo-380508`.`analytics`.`fct_churn`
),

-- Get expansion events
expansion_summary AS (
  SELECT
    customer_id,
    COUNT(*) AS expansion_count,
    SUM(expansion_arr) AS total_expansion_arr,
    MAX(expansion_date) AS last_expansion_date
  FROM `jsk-dataplex-demo-380508`.`analytics`.`fct_expansion`
  GROUP BY customer_id
),

final AS (
  SELECT
    -- Customer identity
    c.customer_id,
    c.customer_key,
    c.customer_name,
    c.customer_email,
    c.segment,
    c.plan_tier,

    -- Lifecycle dates
    coh.first_revenue_date AS acquisition_date,
    coh.last_revenue_date AS last_revenue_date,
    ch.churn_date,

    -- Tenure
    DATE_DIFF(COALESCE(ch.churn_date, CURRENT_DATE()), coh.first_revenue_date, DAY) AS customer_lifetime_days,
    ROUND(DATE_DIFF(COALESCE(ch.churn_date, CURRENT_DATE()), coh.first_revenue_date, DAY) / 30.0, 1) AS customer_lifetime_months,

    -- Revenue metrics
    coh.lifetime_gross_revenue,
    coh.lifetime_net_revenue,
    c.mrr_amount AS current_mrr,
    c.mrr_amount * 12 AS current_arr,

    -- LTV (simple)
    coh.lifetime_net_revenue AS ltv_actual,
    CASE
      WHEN c.is_active THEN coh.lifetime_net_revenue + (c.mrr_amount * 12)  -- Add projected next year
      ELSE coh.lifetime_net_revenue
    END AS ltv_projected,

    -- Cohort
    coh.cohort_month,
    coh.cohort_segment,

    -- Activity
    coh.months_with_revenue,
    coh.is_active_90d,

    -- Health (current state)
    h.health_score,
    h.risk_category,
    h.days_since_last_activity,

    -- Expansion
    COALESCE(e.expansion_count, 0) AS expansion_count,
    COALESCE(e.total_expansion_arr, 0) AS total_expansion_arr,
    e.last_expansion_date,

    -- Status flags
    c.is_active AS is_currently_active,
    c.has_churned,
    CASE WHEN ch.churn_date IS NOT NULL THEN TRUE ELSE FALSE END AS has_churned_flag,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM customers c
  LEFT JOIN cohorts coh ON c.customer_id = coh.customer_id
  LEFT JOIN health h ON c.customer_id = h.customer_id
  LEFT JOIN churned_customers ch ON c.customer_id = ch.customer_id
  LEFT JOIN expansion_summary e ON c.customer_id = e.customer_id
)

SELECT * FROM final
    );
  

  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_revenue__cohorts`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Revenue cohort analysis.

Grain: One row per customer with cohort assignment
Purpose: Cohort-based revenue tracking for retention analysis
*/

WITH customers AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__spine`
),

daily_revenue AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_revenue__daily`
),

-- Determine customer cohort (first revenue month)
customer_cohorts AS (
  SELECT
    customer_id,
    DATE_TRUNC(MIN(revenue_date), MONTH) AS cohort_month
  FROM daily_revenue
  GROUP BY customer_id
),

-- Calculate lifetime revenue by cohort
cohort_revenue AS (
  SELECT
    cc.cohort_month,
    cc.customer_id,
    c.segment AS cohort_segment,
    c.plan_tier AS initial_plan_tier,

    -- Revenue metrics
    SUM(dr.gross_revenue) AS lifetime_gross_revenue,
    SUM(dr.net_revenue) AS lifetime_net_revenue,
    COUNT(DISTINCT DATE_TRUNC(dr.revenue_date, MONTH)) AS months_with_revenue,

    -- First and last revenue dates
    MIN(dr.revenue_date) AS first_revenue_date,
    MAX(dr.revenue_date) AS last_revenue_date,

    -- Activity flags
    MAX(CASE WHEN dr.revenue_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 90 DAY) THEN 1 ELSE 0 END) AS is_active_90d

  FROM customer_cohorts cc
  INNER JOIN customers c ON cc.customer_id = c.customer_id
  LEFT JOIN daily_revenue dr ON cc.customer_id = dr.customer_id
  GROUP BY cc.cohort_month, cc.customer_id, c.segment, c.plan_tier
)

SELECT * FROM cohort_revenue
    );
  
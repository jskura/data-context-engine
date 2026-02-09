
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__health_signals`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Customer health signals (churn risk indicators).

Grain: One row per customer (current state)
Purpose: Calculate churn risk factors for customer health scoring
*/

WITH customer_spine AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__spine`
),

daily_usage AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__daily_usage`
),

-- Calculate usage trends (last 30 days vs previous 30 days)
recent_usage AS (
  SELECT
    customer_id,
    SUM(CASE WHEN activity_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY) THEN engagement_score ELSE 0 END) AS usage_last_30d,
    SUM(CASE WHEN activity_date BETWEEN DATE_SUB(CURRENT_DATE(), INTERVAL 60 DAY) AND DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY) THEN engagement_score ELSE 0 END) AS usage_prev_30d,
    COUNT(DISTINCT CASE WHEN activity_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY) THEN activity_date END) AS active_days_last_30d,
    MAX(activity_date) AS last_activity_date
  FROM daily_usage
  GROUP BY customer_id
),

-- Calculate health signals
health_signals AS (
  SELECT
    c.customer_id,
    c.customer_name,
    c.segment,
    c.plan_tier,
    c.mrr_amount,
    c.is_active,

    -- Usage signals
    COALESCE(u.usage_last_30d, 0) AS usage_last_30d,
    COALESCE(u.usage_prev_30d, 0) AS usage_prev_30d,
    COALESCE(u.active_days_last_30d, 0) AS active_days_last_30d,
    u.last_activity_date,

    -- Days since last activity
    DATE_DIFF(CURRENT_DATE(), u.last_activity_date, DAY) AS days_since_last_activity,

    -- Usage trend (declining usage is a churn signal)
    CASE
      WHEN u.usage_prev_30d = 0 THEN 0
      ELSE ROUND((u.usage_last_30d - u.usage_prev_30d) / u.usage_prev_30d, 2)
    END AS usage_trend_pct,

    -- Churn risk flags
    CASE WHEN DATE_DIFF(CURRENT_DATE(), u.last_activity_date, DAY) > 14 THEN TRUE ELSE FALSE END AS inactive_2_weeks,
    CASE WHEN DATE_DIFF(CURRENT_DATE(), u.last_activity_date, DAY) > 30 THEN TRUE ELSE FALSE END AS inactive_30_days,
    CASE WHEN u.active_days_last_30d < 5 THEN TRUE ELSE FALSE END AS low_engagement,
    CASE WHEN u.usage_last_30d < u.usage_prev_30d * 0.5 THEN TRUE ELSE FALSE END AS usage_declining,

    -- Overall health score (0-100)
    CASE
      WHEN c.is_active = FALSE THEN 0
      WHEN u.last_activity_date IS NULL THEN 10
      WHEN DATE_DIFF(CURRENT_DATE(), u.last_activity_date, DAY) > 30 THEN 20
      WHEN u.active_days_last_30d < 5 THEN 40
      WHEN u.usage_last_30d < u.usage_prev_30d * 0.5 THEN 60
      WHEN u.active_days_last_30d >= 20 THEN 100
      WHEN u.active_days_last_30d >= 10 THEN 80
      ELSE 70
    END AS health_score,

    -- Risk category
    CASE
      WHEN c.is_active = FALSE THEN 'Churned'
      WHEN DATE_DIFF(CURRENT_DATE(), u.last_activity_date, DAY) > 30 THEN 'Critical'
      WHEN u.active_days_last_30d < 5 OR u.usage_last_30d < u.usage_prev_30d * 0.5 THEN 'At Risk'
      WHEN u.active_days_last_30d >= 20 THEN 'Healthy'
      ELSE 'Moderate'
    END AS risk_category

  FROM customer_spine c
  LEFT JOIN recent_usage u ON c.customer_id = u.customer_id
)

SELECT * FROM health_signals
    );
  
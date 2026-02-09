
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`dim_users`
      
    
    

    
    OPTIONS()
    as (
      

/*
Dimension: Users (individual users in the product).

Grain: One row per user
Purpose: User master dimension for product analytics

Note: In ModernSaaS, users are individuals who log in to the product.
      This differs from customers (billing accounts) and accounts (organizations).
*/

WITH segment_users AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__users`
),

user_activity AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_user__activity_daily`
),

-- Calculate user metrics
user_metrics AS (
  SELECT
    user_id,
    MIN(activity_date) AS first_active_date,
    MAX(activity_date) AS last_active_date,
    COUNT(DISTINCT activity_date) AS total_active_days,
    SUM(total_events) AS lifetime_events
  FROM user_activity
  GROUP BY user_id
),

final AS (
  SELECT
    -- Primary key
    u.user_id,

    -- User attributes
    u.user_email,

    -- Activity metrics
    m.first_active_date,
    m.last_active_date,
    m.total_active_days,
    m.lifetime_events,

    -- Derived flags
    CASE
      WHEN m.last_active_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY) THEN TRUE
      ELSE FALSE
    END AS is_active_30d,

    CASE
      WHEN m.last_active_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 90 DAY) THEN TRUE
      ELSE FALSE
    END AS is_active_90d,

    -- User lifetime (days)
    DATE_DIFF(COALESCE(m.last_active_date, DATE(u.user_first_seen_at)), DATE(u.user_first_seen_at), DAY) AS user_lifetime_days,

    -- Timestamps
    u.user_first_seen_at AS user_created_at,
    u.user_last_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM segment_users u
  LEFT JOIN user_metrics m ON u.user_id = m.user_id
)

SELECT * FROM final
    );
  
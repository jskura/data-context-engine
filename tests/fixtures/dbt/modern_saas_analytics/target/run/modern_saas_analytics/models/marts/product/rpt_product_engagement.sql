
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`rpt_product_engagement`
      
    
    

    
    OPTIONS()
    as (
      

/*
Report: Product Engagement Dashboard.

Grain: Monthly summary metrics
Purpose: High-level product engagement KPIs for executive dashboard

THIS DEMONSTRATES "ENGAGEMENT" AMBIGUITY:
- Could mean: login frequency, time spent, feature touches, actions per session
- This report uses multiple engagement metrics
*/

WITH user_activity AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_user__activity_daily`
),

session_facts AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_session__facts`
),

-- Monthly active users (MAU)
monthly_active_users AS (
  SELECT
    DATE_TRUNC(activity_date, MONTH) AS month_date,
    COUNT(DISTINCT user_id) AS mau
  FROM user_activity
  GROUP BY DATE_TRUNC(activity_date, MONTH)
),

-- Daily active users (DAU) average per month
daily_active_users AS (
  SELECT
    DATE_TRUNC(activity_date, MONTH) AS month_date,
    AVG(daily_users) AS avg_dau
  FROM (
    SELECT
      activity_date,
      COUNT(DISTINCT user_id) AS daily_users
    FROM user_activity
    GROUP BY activity_date
  )
  GROUP BY DATE_TRUNC(activity_date, MONTH)
),

-- Engagement depth per month
monthly_engagement AS (
  SELECT
    DATE_TRUNC(activity_date, MONTH) AS month_date,
    AVG(total_events) AS avg_events_per_user_day,
    AVG(track_events) AS avg_track_events_per_user_day,
    AVG(page_views) AS avg_page_views_per_user_day,
    SUM(total_events) AS total_events_month
  FROM user_activity
  GROUP BY DATE_TRUNC(activity_date, MONTH)
),

-- Session metrics
monthly_sessions AS (
  SELECT
    DATE_TRUNC(DATE(session_start), MONTH) AS month_date,
    COUNT(session_id) AS total_sessions,
    AVG(session_duration_seconds) AS avg_session_duration_seconds,
    AVG(total_events) AS avg_events_per_session
  FROM session_facts
  GROUP BY 1
),

final AS (
  SELECT
    mau.month_date,

    -- User metrics
    mau.mau AS monthly_active_users,
    dau.avg_dau AS avg_daily_active_users,

    -- DAU/MAU ratio (stickiness)
    ROUND(dau.avg_dau / mau.mau, 4) AS dau_mau_ratio,

    -- Engagement metrics
    me.avg_events_per_user_day,
    me.avg_track_events_per_user_day,
    me.avg_page_views_per_user_day,
    me.total_events_month,

    -- Session metrics
    ms.total_sessions,
    ms.avg_session_duration_seconds,
    ROUND(ms.avg_session_duration_seconds / 60.0, 2) AS avg_session_duration_minutes,
    ms.avg_events_per_session,

    -- Derived metrics
    ROUND(ms.total_sessions / mau.mau, 2) AS sessions_per_user,

    -- Overall engagement score (composite)
    ROUND(
      (dau.avg_dau / mau.mau * 100) +  -- Stickiness weight
      (LEAST(me.avg_events_per_user_day, 50) * 2) +  -- Activity weight (capped at 50)
      (LEAST(ms.avg_session_duration_seconds / 60, 30))  -- Duration weight (capped at 30 min)
    , 2) AS engagement_score,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM monthly_active_users mau
  LEFT JOIN daily_active_users dau ON mau.month_date = dau.month_date
  LEFT JOIN monthly_engagement me ON mau.month_date = me.month_date
  LEFT JOIN monthly_sessions ms ON mau.month_date = ms.month_date
)

SELECT * FROM final
    );
  
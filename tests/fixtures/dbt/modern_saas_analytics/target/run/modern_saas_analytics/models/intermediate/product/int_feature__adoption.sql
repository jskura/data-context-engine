
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_feature__adoption`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Feature adoption metrics.

Grain: One row per feature per time period
Purpose: Track feature adoption rates and usage penetration
*/

WITH track_events AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__tracks`
),

users AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__users`
),

-- Define features to track
features AS (
  SELECT 'API Access' AS feature_name, 'api%' AS event_pattern UNION ALL
  SELECT 'Reporting', '%report%' UNION ALL
  SELECT 'Time Tracking', '%time%track%' UNION ALL
  SELECT 'File Upload', '%file%upload%' UNION ALL
  SELECT 'Collaboration', '%invite%|%comment%|%share%' UNION ALL
  SELECT 'Project Management', '%project%create%|%task%create%'
),

-- Calculate feature usage
feature_usage AS (
  SELECT
    f.feature_name,
    DATE_TRUNC(t.event_timestamp, MONTH) AS month_date,
    COUNT(DISTINCT t.user_id) AS users_using_feature,
    COUNT(t.event_id) AS feature_usage_count

  FROM features f
  CROSS JOIN track_events t
  WHERE REGEXP_CONTAINS(LOWER(t.event_name), f.event_pattern)
  GROUP BY f.feature_name, DATE_TRUNC(t.event_timestamp, MONTH)
),

-- Calculate total active users per month
monthly_active_users AS (
  SELECT
    DATE_TRUNC(event_timestamp, MONTH) AS month_date,
    COUNT(DISTINCT user_id) AS total_active_users
  FROM track_events
  GROUP BY DATE_TRUNC(event_timestamp, MONTH)
),

-- Join to calculate adoption rate
feature_adoption AS (
  SELECT
    fu.feature_name,
    fu.month_date,
    fu.users_using_feature,
    fu.feature_usage_count,
    mau.total_active_users,

    -- Adoption rate
    ROUND(fu.users_using_feature / mau.total_active_users, 4) AS adoption_rate,

    -- Usage intensity (events per user)
    ROUND(fu.feature_usage_count / fu.users_using_feature, 2) AS avg_usage_per_user

  FROM feature_usage fu
  INNER JOIN monthly_active_users mau ON fu.month_date = mau.month_date
)

SELECT * FROM feature_adoption
    );
  
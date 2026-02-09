
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_user__activity_daily`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: User daily activity aggregations.

Grain: One row per user per day
Purpose: Daily user engagement metrics for MAU/DAU calculations
*/

WITH track_events AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__tracks`
),

page_views AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__pages`
),

-- Combine tracks and pages for comprehensive activity
daily_activity AS (
  SELECT
    user_id,
    DATE(event_timestamp) AS activity_date,
    'track' AS activity_type,
    event_id,
    event_name AS activity_name
  FROM track_events
  WHERE user_id IS NOT NULL

  UNION ALL

  SELECT
    user_id,
    DATE(event_timestamp) AS activity_date,
    'page' AS activity_type,
    event_id,
    page_path AS activity_name
  FROM page_views
  WHERE user_id IS NOT NULL
),

-- Aggregate to user-day level
user_daily_activity AS (
  SELECT
    user_id,
    activity_date,

    -- Activity counts
    COUNT(DISTINCT CASE WHEN activity_type = 'track' THEN event_id END) AS track_events,
    COUNT(DISTINCT CASE WHEN activity_type = 'page' THEN event_id END) AS page_views,
    COUNT(DISTINCT event_id) AS total_events,

    -- Activity flags
    MAX(CASE WHEN activity_type = 'track' THEN 1 ELSE 0 END) AS had_track_events,
    MAX(CASE WHEN activity_type = 'page' THEN 1 ELSE 0 END) AS had_page_views,

    -- First and last activity timestamps
    MIN(activity_date) AS first_activity,
    MAX(activity_date) AS last_activity

  FROM daily_activity
  GROUP BY user_id, activity_date
)

SELECT * FROM user_daily_activity
    );
  
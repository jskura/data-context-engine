
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__daily_usage`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Customer daily usage aggregations.

Grain: One row per customer per day
Purpose: Daily activity metrics for engagement tracking
*/

WITH track_events AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__tracks`
),

page_views AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__pages`
),

-- Aggregate daily user activity
daily_activity AS (
  SELECT
    user_id AS customer_id,  -- In this model, user_id maps to customer
    DATE(event_timestamp) AS activity_date,

    COUNT(DISTINCT CASE WHEN event_name = 'task_created' THEN event_id END) AS tasks_created,
    COUNT(DISTINCT CASE WHEN event_name = 'project_created' THEN event_id END) AS projects_created,
    COUNT(DISTINCT CASE WHEN feature_category = 'API Usage' THEN event_id END) AS api_calls,
    COUNT(DISTINCT CASE WHEN feature_category = 'Reporting' THEN event_id END) AS report_views,
    COUNT(DISTINCT CASE WHEN feature_category = 'Time Tracking' THEN event_id END) AS time_tracking_events,
    COUNT(DISTINCT event_id) AS total_events,

    COUNT(DISTINCT feature_category) AS distinct_features_used

  FROM track_events
  WHERE user_id IS NOT NULL
  GROUP BY user_id, DATE(event_timestamp)
),

-- Aggregate page views
daily_pages AS (
  SELECT
    user_id AS customer_id,
    DATE(event_timestamp) AS activity_date,
    COUNT(DISTINCT event_id) AS page_views,
    COUNT(DISTINCT page_path) AS distinct_pages_viewed
  FROM page_views
  WHERE user_id IS NOT NULL
  GROUP BY user_id, DATE(event_timestamp)
),

-- Combine
combined_activity AS (
  SELECT
    COALESCE(a.customer_id, p.customer_id) AS customer_id,
    COALESCE(a.activity_date, p.activity_date) AS activity_date,

    -- Event metrics
    COALESCE(a.tasks_created, 0) AS tasks_created,
    COALESCE(a.projects_created, 0) AS projects_created,
    COALESCE(a.api_calls, 0) AS api_calls,
    COALESCE(a.report_views, 0) AS report_views,
    COALESCE(a.time_tracking_events, 0) AS time_tracking_events,
    COALESCE(a.total_events, 0) AS total_events,
    COALESCE(a.distinct_features_used, 0) AS distinct_features_used,

    -- Page metrics
    COALESCE(p.page_views, 0) AS page_views,
    COALESCE(p.distinct_pages_viewed, 0) AS distinct_pages_viewed,

    -- Overall engagement score (simple sum)
    COALESCE(a.total_events, 0) + COALESCE(p.page_views, 0) AS engagement_score

  FROM daily_activity a
  FULL OUTER JOIN daily_pages p
    ON a.customer_id = p.customer_id
    AND a.activity_date = p.activity_date
)

SELECT * FROM combined_activity
    );
  
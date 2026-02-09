
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_session__facts`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Session-level facts.

Grain: One row per user session
Purpose: Session-based engagement metrics

Session Definition: Events within 30 minutes of each other
*/

WITH all_events AS (
  SELECT
    user_id,
    event_timestamp,
    event_id,
    'track' AS event_type,
    event_name
  FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__tracks`
  WHERE user_id IS NOT NULL

  UNION ALL

  SELECT
    user_id,
    event_timestamp,
    event_id,
    'page' AS event_type,
    page_path AS event_name
  FROM `jsk-dataplex-demo-380508`.`staging`.`stg_segment__pages`
  WHERE user_id IS NOT NULL
),

-- Create session boundaries (events > 30 min apart start new session)
events_with_session AS (
  SELECT
    *,
    -- Session start flag (first event or > 30 min since last event)
    CASE
      WHEN LAG(event_timestamp) OVER (PARTITION BY user_id ORDER BY event_timestamp) IS NULL THEN 1
      WHEN TIMESTAMP_DIFF(event_timestamp, LAG(event_timestamp) OVER (PARTITION BY user_id ORDER BY event_timestamp), MINUTE) > 30 THEN 1
      ELSE 0
    END AS is_session_start
  FROM all_events
),

-- Assign session IDs
events_with_session_id AS (
  SELECT
    *,
    SUM(is_session_start) OVER (PARTITION BY user_id ORDER BY event_timestamp) AS session_number
  FROM events_with_session
),

-- Aggregate to session level
session_facts AS (
  SELECT
    to_hex(md5(cast(coalesce(cast(user_id as string), '_dbt_utils_surrogate_key_null_') || '-' || coalesce(cast(session_number as string), '_dbt_utils_surrogate_key_null_') as string))) AS session_id,
    user_id,
    session_number,

    -- Session timing
    MIN(event_timestamp) AS session_start,
    MAX(event_timestamp) AS session_end,
    TIMESTAMP_DIFF(MAX(event_timestamp), MIN(event_timestamp), SECOND) AS session_duration_seconds,

    -- Event counts
    COUNT(event_id) AS total_events,
    COUNT(DISTINCT CASE WHEN event_type = 'track' THEN event_id END) AS track_events,
    COUNT(DISTINCT CASE WHEN event_type = 'page' THEN event_id END) AS page_views,

    -- Engagement score (simple count)
    COUNT(event_id) AS engagement_score

  FROM events_with_session_id
  GROUP BY user_id, session_number
)

SELECT * FROM session_facts
    );
  
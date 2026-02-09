

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_segment__tracks`
  OPTIONS()
  as 

/*
Staging model for Segment track events (user actions/feature usage).

Source: Segment Product Analytics
Grain: One row per event
Purpose: Track user behavior and feature usage

Key Events:
- task_created
- project_created
- feature_used
- invite_sent
- file_uploaded
- comment_added
- api_call_made
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`segment`.`tracks`
),

renamed AS (
  SELECT
    -- Event ID
    id AS event_id,

    -- User identifiers
    user_id,
    anonymous_id,

    -- Event details
    event AS event_name,
    properties,  -- JSON event properties

    -- Feature categorization
    CASE
      WHEN event LIKE '%api%' THEN 'API Usage'
      WHEN event LIKE '%report%' THEN 'Reporting'
      WHEN event LIKE '%time%track%' THEN 'Time Tracking'
      WHEN event IN ('task_created', 'project_created', 'comment_added') THEN 'Core Features'
      ELSE 'Other'
    END AS feature_category,

    -- Timestamps
    timestamp AS event_timestamp,
    received_at AS event_received_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


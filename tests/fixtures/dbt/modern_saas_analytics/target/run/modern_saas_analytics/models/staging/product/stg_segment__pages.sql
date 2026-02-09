

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_segment__pages`
  OPTIONS()
  as 

/*
Staging model for Segment page view events.

Source: Segment Product Analytics
Grain: One row per page view
Purpose: Track navigation and page engagement
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`segment`.`pages`
),

renamed AS (
  SELECT
    -- Event ID
    id AS event_id,

    -- User identifiers
    user_id,
    anonymous_id,

    -- Page details
    path AS page_path,
    title AS page_title,
    referrer,

    -- Page categorization
    CASE
      WHEN path LIKE '/dashboard%' THEN 'Dashboard'
      WHEN path LIKE '/projects%' THEN 'Projects'
      WHEN path LIKE '/tasks%' THEN 'Tasks'
      WHEN path LIKE '/reports%' THEN 'Reports'
      WHEN path LIKE '/settings%' THEN 'Settings'
      ELSE 'Other'
    END AS page_category,

    -- Timestamps
    timestamp AS event_timestamp,
    received_at AS event_received_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


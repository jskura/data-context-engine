

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_segment__identifies`
  OPTIONS()
  as 

/*
Staging model for Segment identify events (user identification).

Source: Segment Product Analytics
Grain: One row per identify event
Purpose: Track when users are identified and their traits
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`segment`.`identifies`
),

renamed AS (
  SELECT
    -- Event ID
    id AS event_id,

    -- User identifiers
    user_id,
    anonymous_id,

    -- User traits
    email AS user_email,
    traits,  -- JSON column with user properties

    -- Timestamps
    timestamp AS event_timestamp,
    received_at AS event_received_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
  WHERE user_id IS NOT NULL  -- Must have identified user
)

SELECT * FROM renamed;


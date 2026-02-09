

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_segment__users`
  OPTIONS()
  as 

/*
Staging model for Segment user profiles (denormalized from identify events).

Source: Segment Product Analytics
Grain: One row per user
Purpose: Current user profile and attributes
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`segment`.`users`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS user_id,

    -- User attributes
    email AS user_email,
    traits,  -- JSON user properties

    -- Timestamps
    created_at AS user_first_seen_at,
    updated_at AS user_last_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;




  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_zendesk__satisfaction`
  OPTIONS()
  as 

/*
Staging model for Zendesk CSAT satisfaction ratings.

Source: Zendesk Support
Grain: One row per satisfaction rating
Purpose: Track customer satisfaction with support interactions
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`zendesk`.`satisfaction_ratings`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS rating_id,

    -- Foreign Keys
    ticket_id,
    assignee_id AS agent_user_id,
    requester_id AS customer_user_id,

    -- Rating details
    score AS csat_score,  -- 'good' or 'bad'
    comment AS feedback_comment,

    -- Numeric score for aggregation
    CASE
      WHEN score = 'good' THEN 1
      WHEN score = 'bad' THEN 0
      ELSE NULL
    END AS csat_numeric,

    -- Derived flag
    CASE
      WHEN score = 'good' THEN TRUE
      ELSE FALSE
    END AS is_satisfied,

    -- Timestamps
    created_at AS rating_created_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
  WHERE score IS NOT NULL  -- Must have a rating
)

SELECT * FROM renamed;


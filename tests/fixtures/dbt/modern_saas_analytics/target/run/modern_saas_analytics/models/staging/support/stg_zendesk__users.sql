

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_zendesk__users`
  OPTIONS()
  as 

/*
Staging model for Zendesk users (both requesters and agents).

Source: Zendesk Support
Grain: One row per Zendesk user
Purpose: User profiles for support interactions
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`zendesk`.`users`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS zendesk_user_id,

    -- User attributes
    email AS user_email,
    name AS user_name,
    role AS user_role,

    -- Derived flags
    CASE
      WHEN role IN ('agent', 'admin') THEN TRUE
      ELSE FALSE
    END AS is_support_agent,

    CASE
      WHEN role = 'end-user' THEN TRUE
      ELSE FALSE
    END AS is_customer,

    -- Timestamps
    created_at AS user_created_at,
    updated_at AS user_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


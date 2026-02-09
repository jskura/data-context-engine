

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_zendesk__tickets`
  OPTIONS()
  as 

/*
Staging model for Zendesk support tickets.

Source: Zendesk Support
Grain: One row per ticket
Purpose: Track customer support requests and resolution
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`zendesk`.`tickets`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS ticket_id,

    -- Foreign Keys
    requester_id AS requester_user_id,
    assignee_id AS assignee_user_id,

    -- Ticket details
    subject AS ticket_subject,
    description AS ticket_description,
    status AS ticket_status,
    priority AS ticket_priority,
    type AS ticket_type,

    -- Derived flags
    CASE
      WHEN status IN ('new', 'open', 'pending') THEN TRUE
      ELSE FALSE
    END AS is_open,

    CASE
      WHEN status IN ('solved', 'closed') THEN TRUE
      ELSE FALSE
    END AS is_resolved,

    CASE
      WHEN priority IN ('high', 'urgent') THEN TRUE
      ELSE FALSE
    END AS is_high_priority,

    -- Timestamps
    created_at AS ticket_created_at,
    updated_at AS ticket_updated_at,
    solved_at AS ticket_solved_at,
    closed_at AS ticket_closed_at,

    -- Resolution time (hours)
    CASE
      WHEN solved_at IS NOT NULL THEN
        TIMESTAMP_DIFF(solved_at, created_at, HOUR)
      ELSE NULL
    END AS resolution_time_hours,

    -- First response time (will be calculated in intermediate layer)

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


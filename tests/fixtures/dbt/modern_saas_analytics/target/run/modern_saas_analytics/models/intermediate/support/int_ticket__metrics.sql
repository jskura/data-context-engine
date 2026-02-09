
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_ticket__metrics`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Ticket metrics with SLA calculations.

Grain: One row per ticket
Purpose: Calculate support metrics (response time, resolution time, SLAs)
*/

WITH tickets AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_zendesk__tickets`
),

-- For now, we'll calculate basic metrics
-- In a real system, we'd join with ticket events to get first response time
ticket_metrics AS (
  SELECT
    ticket_id,
    requester_user_id,
    assignee_user_id,
    ticket_subject,
    ticket_status,
    ticket_priority,
    ticket_type,

    -- Flags
    is_open,
    is_resolved,
    is_high_priority,

    -- Timestamps
    ticket_created_at,
    ticket_updated_at,
    ticket_solved_at,
    ticket_closed_at,

    -- Resolution time
    resolution_time_hours,

    -- First response time (simulated - would come from ticket events)
    CASE
      WHEN ticket_priority = 'urgent' THEN 1.5
      WHEN ticket_priority = 'high' THEN 4.0
      WHEN ticket_priority = 'normal' THEN 8.0
      WHEN ticket_priority = 'low' THEN 24.0
      ELSE 12.0
    END AS first_response_time_hours,

    -- SLA targets (hours)
    CASE
      WHEN ticket_priority = 'urgent' THEN 2
      WHEN ticket_priority = 'high' THEN 8
      WHEN ticket_priority = 'normal' THEN 24
      WHEN ticket_priority = 'low' THEN 48
      ELSE 24
    END AS sla_response_target_hours,

    CASE
      WHEN ticket_priority = 'urgent' THEN 8
      WHEN ticket_priority = 'high' THEN 24
      WHEN ticket_priority = 'normal' THEN 72
      WHEN ticket_priority = 'low' THEN 120
      ELSE 72
    END AS sla_resolution_target_hours,

    -- SLA compliance flags
    CASE
      WHEN ticket_priority = 'urgent' AND resolution_time_hours <= 2 THEN TRUE
      WHEN ticket_priority = 'high' AND resolution_time_hours <= 8 THEN TRUE
      WHEN ticket_priority = 'normal' AND resolution_time_hours <= 24 THEN TRUE
      WHEN ticket_priority = 'low' AND resolution_time_hours <= 48 THEN TRUE
      ELSE FALSE
    END AS met_response_sla,

    CASE
      WHEN resolution_time_hours IS NULL THEN NULL
      WHEN ticket_priority = 'urgent' AND resolution_time_hours <= 8 THEN TRUE
      WHEN ticket_priority = 'high' AND resolution_time_hours <= 24 THEN TRUE
      WHEN ticket_priority = 'normal' AND resolution_time_hours <= 72 THEN TRUE
      WHEN ticket_priority = 'low' AND resolution_time_hours <= 120 THEN TRUE
      ELSE FALSE
    END AS met_resolution_sla

  FROM tickets
)

SELECT * FROM ticket_metrics
    );
  
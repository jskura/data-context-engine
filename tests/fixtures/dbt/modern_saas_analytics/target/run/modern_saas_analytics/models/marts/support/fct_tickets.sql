
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_tickets`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Support Tickets.

Grain: One row per ticket
Purpose: Support ticket details and SLA compliance

THIS DEMONSTRATES "TICKET" AMBIGUITY:
- All tickets (this table)
- Open tickets only
- Resolved tickets only
- By priority (urgent vs low)
*/

WITH ticket_metrics AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_ticket__metrics`
),

final AS (
  SELECT
    -- Keys
    ticket_id,
    requester_user_id,
    assignee_user_id,

    -- Ticket details
    ticket_subject,
    ticket_status,  -- new, open, pending, solved, closed
    ticket_priority,  -- low, normal, high, urgent
    ticket_type,  -- question, incident, problem, task

    -- Flags
    is_open,
    is_resolved,
    is_high_priority,

    -- Timestamps
    ticket_created_at,
    ticket_updated_at,
    ticket_solved_at,
    ticket_closed_at,

    -- Response and resolution metrics
    first_response_time_hours,
    resolution_time_hours,

    -- SLA targets
    sla_response_target_hours,
    sla_resolution_target_hours,

    -- SLA compliance
    met_response_sla,
    met_resolution_sla,

    CASE
      WHEN met_response_sla = TRUE AND met_resolution_sla = TRUE THEN 'Met All SLAs'
      WHEN met_response_sla = FALSE AND met_resolution_sla = FALSE THEN 'Missed All SLAs'
      WHEN met_response_sla = TRUE THEN 'Met Response Only'
      WHEN met_resolution_sla = TRUE THEN 'Met Resolution Only'
      ELSE 'Unknown'
    END AS sla_compliance_status,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM ticket_metrics
)

SELECT * FROM final
    );
  
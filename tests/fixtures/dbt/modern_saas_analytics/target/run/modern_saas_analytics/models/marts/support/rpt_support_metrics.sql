
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`rpt_support_metrics`
      
    
    

    
    OPTIONS()
    as (
      

/*
Report: Support Metrics Dashboard.

Grain: Monthly summary
Purpose: Support KPIs including volume, SLAs, and CSAT

THIS DEMONSTRATES "RESPONSE TIME" AND "SATISFACTION" AMBIGUITY:
- Response Time: First response vs average response vs time to resolution
- Satisfaction: CSAT vs NPS vs CES
*/

WITH tickets AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`fct_tickets`
),

csat_scores AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_csat__scores`
  WHERE aggregation_level = 'overall_month'
),

monthly_ticket_metrics AS (
  SELECT
    DATE_TRUNC(ticket_created_at, MONTH) AS month_date,

    -- Volume metrics
    COUNT(ticket_id) AS total_tickets,
    COUNT(CASE WHEN is_open THEN ticket_id END) AS open_tickets,
    COUNT(CASE WHEN is_resolved THEN ticket_id END) AS resolved_tickets,
    COUNT(CASE WHEN is_high_priority THEN ticket_id END) AS high_priority_tickets,

    -- Tickets by type
    COUNT(CASE WHEN ticket_type = 'question' THEN ticket_id END) AS questions,
    COUNT(CASE WHEN ticket_type = 'incident' THEN ticket_id END) AS incidents,
    COUNT(CASE WHEN ticket_type = 'problem' THEN ticket_id END) AS problems,

    -- Response time metrics
    AVG(first_response_time_hours) AS avg_first_response_hours,
    AVG(CASE WHEN is_high_priority THEN first_response_time_hours END) AS avg_first_response_high_priority,
    APPROX_QUANTILES(first_response_time_hours, 20)[OFFSET(19)] AS p95_first_response_hours,

    -- Resolution time metrics
    AVG(resolution_time_hours) AS avg_resolution_hours,
    AVG(CASE WHEN is_high_priority THEN resolution_time_hours END) AS avg_resolution_high_priority,
    APPROX_QUANTILES(resolution_time_hours, 20)[OFFSET(19)] AS p95_resolution_hours,

    -- SLA compliance
    SUM(CASE WHEN met_response_sla THEN 1 ELSE 0 END) / COUNT(ticket_id) AS response_sla_compliance_rate,
    SUM(CASE WHEN met_resolution_sla THEN 1 ELSE 0 END) / COUNT(CASE WHEN is_resolved THEN ticket_id END) AS resolution_sla_compliance_rate

  FROM tickets
  GROUP BY DATE_TRUNC(ticket_created_at, MONTH)
),

final AS (
  SELECT
    tm.month_date,

    -- Ticket volume
    tm.total_tickets,
    tm.open_tickets,
    tm.resolved_tickets,
    tm.high_priority_tickets,
    tm.questions,
    tm.incidents,
    tm.problems,

    -- Response times
    ROUND(tm.avg_first_response_hours, 2) AS avg_first_response_hours,
    ROUND(tm.avg_first_response_high_priority, 2) AS avg_first_response_high_priority_hours,
    ROUND(tm.p95_first_response_hours, 2) AS p95_first_response_hours,

    -- Resolution times
    ROUND(tm.avg_resolution_hours, 2) AS avg_resolution_hours,
    ROUND(tm.avg_resolution_high_priority, 2) AS avg_resolution_high_priority_hours,
    ROUND(tm.p95_resolution_hours, 2) AS p95_resolution_hours,

    -- SLA compliance
    ROUND(tm.response_sla_compliance_rate, 4) AS response_sla_compliance_rate,
    ROUND(tm.resolution_sla_compliance_rate, 4) AS resolution_sla_compliance_rate,

    -- CSAT metrics
    cs.total_ratings AS csat_responses,
    cs.csat_score AS csat_score,  -- % satisfied (good ratings / total)
    cs.satisfied_count,

    -- Overall support health score (0-100)
    ROUND(
      (tm.resolution_sla_compliance_rate * 40) +  -- SLA compliance weight (40%)
      (cs.csat_score * 40) +  -- Customer satisfaction weight (40%)
      (LEAST(100.0 / (tm.avg_first_response_hours + 1), 20))  -- Response speed weight (20%, capped)
    , 2) AS support_health_score,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM monthly_ticket_metrics tm
  LEFT JOIN csat_scores cs
    ON DATE(tm.month_date) = cs.period_start
)

SELECT * FROM final
    );
  
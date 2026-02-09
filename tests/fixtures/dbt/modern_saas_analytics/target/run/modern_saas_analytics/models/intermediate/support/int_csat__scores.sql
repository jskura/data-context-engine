
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_csat__scores`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: CSAT score aggregations.

Grain: Multiple grains (agent, ticket type, time period)
Purpose: Aggregate CSAT scores for support quality metrics
*/

WITH satisfaction_ratings AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_zendesk__satisfaction`
),

tickets AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_zendesk__tickets`
),

-- Join ratings with ticket context
ratings_with_context AS (
  SELECT
    s.rating_id,
    s.ticket_id,
    s.agent_user_id,
    s.customer_user_id,
    s.csat_score,
    s.csat_numeric,
    s.is_satisfied,
    s.feedback_comment,
    s.rating_created_at,

    -- Ticket context
    t.ticket_priority,
    t.ticket_type,
    t.resolution_time_hours,

    -- Time dimensions
    DATE(s.rating_created_at) AS rating_date,
    DATE_TRUNC(DATE(s.rating_created_at), WEEK) AS rating_week,
    DATE_TRUNC(DATE(s.rating_created_at), MONTH) AS rating_month

  FROM satisfaction_ratings s
  LEFT JOIN tickets t ON s.ticket_id = t.ticket_id
),

-- Aggregate CSAT by various dimensions
csat_by_agent_month AS (
  SELECT
    agent_user_id,
    rating_month AS period_start,
    'agent_month' AS aggregation_level,

    COUNT(rating_id) AS total_ratings,
    SUM(csat_numeric) AS satisfied_count,
    ROUND(AVG(csat_numeric), 4) AS csat_score,
    AVG(resolution_time_hours) AS avg_resolution_hours

  FROM ratings_with_context
  WHERE agent_user_id IS NOT NULL
  GROUP BY agent_user_id, rating_month
),

csat_by_ticket_type AS (
  SELECT
    ticket_type,
    CAST(NULL AS STRING) AS agent_user_id,
    rating_month AS period_start,
    'ticket_type_month' AS aggregation_level,

    COUNT(rating_id) AS total_ratings,
    SUM(csat_numeric) AS satisfied_count,
    ROUND(AVG(csat_numeric), 4) AS csat_score,
    AVG(resolution_time_hours) AS avg_resolution_hours

  FROM ratings_with_context
  WHERE ticket_type IS NOT NULL
  GROUP BY ticket_type, rating_month
),

csat_overall_monthly AS (
  SELECT
    CAST(NULL AS STRING) AS ticket_type,
    CAST(NULL AS STRING) AS agent_user_id,
    rating_month AS period_start,
    'overall_month' AS aggregation_level,

    COUNT(rating_id) AS total_ratings,
    SUM(csat_numeric) AS satisfied_count,
    ROUND(AVG(csat_numeric), 4) AS csat_score,
    AVG(resolution_time_hours) AS avg_resolution_hours

  FROM ratings_with_context
  GROUP BY rating_month
),

-- Combine all aggregations
combined AS (
  SELECT
    agent_user_id,
    CAST(NULL AS STRING) AS ticket_type,
    period_start,
    aggregation_level,
    total_ratings,
    satisfied_count,
    csat_score,
    avg_resolution_hours
  FROM csat_by_agent_month

  UNION ALL

  SELECT
    agent_user_id,
    ticket_type,
    period_start,
    aggregation_level,
    total_ratings,
    satisfied_count,
    csat_score,
    avg_resolution_hours
  FROM csat_by_ticket_type

  UNION ALL

  SELECT
    agent_user_id,
    ticket_type,
    period_start,
    aggregation_level,
    total_ratings,
    satisfied_count,
    csat_score,
    avg_resolution_hours
  FROM csat_overall_monthly
)

SELECT * FROM combined
    );
  

  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_adoption`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Feature Adoption Funnel.

Grain: One row per user per feature with adoption status
Purpose: Track individual user adoption of features (who has/hasn't adopted each feature)

THIS DEMONSTRATES "ADOPTION" AMBIGUITY:
- Feature adoption (this table)
- Product adoption (overall product usage)
- Plan adoption (upgrade to paid plans)
*/

WITH users AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`dim_users`
),

feature_usage_by_user AS (
  SELECT
    customer_id,
    CASE WHEN SUM(api_calls) > 0 THEN TRUE ELSE FALSE END AS adopted_api_access,
    CASE WHEN SUM(report_views) > 0 THEN TRUE ELSE FALSE END AS adopted_reporting,
    CASE WHEN SUM(time_tracking_events) > 0 THEN TRUE ELSE FALSE END AS adopted_time_tracking,
    CASE WHEN SUM(tasks_created) > 0 THEN TRUE ELSE FALSE END AS adopted_task_management,
    CASE WHEN SUM(projects_created) > 0 THEN TRUE ELSE FALSE END AS adopted_project_management,

    MIN(CASE WHEN api_calls > 0 THEN activity_date END) AS api_access_first_used,
    MIN(CASE WHEN report_views > 0 THEN activity_date END) AS reporting_first_used,
    MIN(CASE WHEN time_tracking_events > 0 THEN activity_date END) AS time_tracking_first_used,
    MIN(CASE WHEN tasks_created > 0 THEN activity_date END) AS task_mgmt_first_used,
    MIN(CASE WHEN projects_created > 0 THEN activity_date END) AS project_mgmt_first_used

  FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__daily_usage`
  GROUP BY customer_id
),

final AS (
  SELECT
    -- User identity
    u.user_id,
    u.user_email,
    u.user_created_at,

    -- Feature adoption flags
    COALESCE(f.adopted_api_access, FALSE) AS adopted_api_access,
    COALESCE(f.adopted_reporting, FALSE) AS adopted_reporting,
    COALESCE(f.adopted_time_tracking, FALSE) AS adopted_time_tracking,
    COALESCE(f.adopted_task_management, FALSE) AS adopted_task_management,
    COALESCE(f.adopted_project_management, FALSE) AS adopted_project_management,

    -- First use dates
    f.api_access_first_used,
    f.reporting_first_used,
    f.time_tracking_first_used,
    f.task_mgmt_first_used,
    f.project_mgmt_first_used,

    -- Time to adopt (days from user creation)
    DATE_DIFF(f.api_access_first_used, DATE(u.user_created_at), DAY) AS days_to_api_adoption,
    DATE_DIFF(f.reporting_first_used, DATE(u.user_created_at), DAY) AS days_to_reporting_adoption,
    DATE_DIFF(f.time_tracking_first_used, DATE(u.user_created_at), DAY) AS days_to_time_tracking_adoption,
    DATE_DIFF(f.task_mgmt_first_used, DATE(u.user_created_at), DAY) AS days_to_task_adoption,
    DATE_DIFF(f.project_mgmt_first_used, DATE(u.user_created_at), DAY) AS days_to_project_adoption,

    -- Overall adoption score (# features adopted)
    (CASE WHEN COALESCE(f.adopted_api_access, FALSE) THEN 1 ELSE 0 END +
     CASE WHEN COALESCE(f.adopted_reporting, FALSE) THEN 1 ELSE 0 END +
     CASE WHEN COALESCE(f.adopted_time_tracking, FALSE) THEN 1 ELSE 0 END +
     CASE WHEN COALESCE(f.adopted_task_management, FALSE) THEN 1 ELSE 0 END +
     CASE WHEN COALESCE(f.adopted_project_management, FALSE) THEN 1 ELSE 0 END) AS features_adopted_count,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM users u
  LEFT JOIN feature_usage_by_user f ON u.user_id = f.customer_id
)

SELECT * FROM final
    );
  
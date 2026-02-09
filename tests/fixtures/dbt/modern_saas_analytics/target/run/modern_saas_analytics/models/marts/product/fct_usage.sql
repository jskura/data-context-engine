
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_usage`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Product Usage Events.

Grain: One row per user per day with usage activity
Purpose: Track product usage at daily level

THIS DEMONSTRATES "USAGE" AMBIGUITY:
- Could mean: API calls, feature usage, session count, time spent, etc.
- This table: General event-level usage
- See also: fct_feature_usage for feature-specific usage
*/

WITH daily_usage AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__daily_usage`
),

users AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`dim_users`
),

final AS (
  SELECT
    -- Keys
    to_hex(md5(cast(coalesce(cast(du.customer_id as string), '_dbt_utils_surrogate_key_null_') || '-' || coalesce(cast(du.activity_date as string), '_dbt_utils_surrogate_key_null_') as string))) AS usage_key,
    du.customer_id AS user_id,  -- In this context, customer_id is actually user_id
    du.activity_date,

    -- Join to user dimension
    u.user_email,

    -- Usage metrics
    du.tasks_created,
    du.projects_created,
    du.api_calls,
    du.report_views,
    du.time_tracking_events,
    du.total_events,
    du.distinct_features_used,
    du.page_views,
    du.distinct_pages_viewed,
    du.engagement_score,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM daily_usage du
  LEFT JOIN users u ON du.customer_id = u.user_id
)

SELECT * FROM final
    );
  
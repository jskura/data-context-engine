
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_feature_usage`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Feature-Level Usage.

Grain: One row per feature per month
Purpose: Track usage of specific product features

THIS DEMONSTRATES "USAGE" AMBIGUITY:
- This is FEATURE usage (API, Reporting, Time Tracking, etc.)
- Different from general "usage" in fct_usage
*/

WITH feature_adoption AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_feature__adoption`
),

final AS (
  SELECT
    -- Keys
    to_hex(md5(cast(coalesce(cast(feature_name as string), '_dbt_utils_surrogate_key_null_') || '-' || coalesce(cast(month_date as string), '_dbt_utils_surrogate_key_null_') as string))) AS feature_usage_key,
    feature_name,
    month_date,

    -- Usage metrics
    users_using_feature,
    feature_usage_count,
    total_active_users,

    -- Rates
    adoption_rate,  -- % of users using this feature
    avg_usage_per_user,  -- Events per user

    -- Feature categorization
    CASE
      WHEN feature_name IN ('API Access') THEN 'Premium'
      WHEN feature_name IN ('Reporting', 'Time Tracking') THEN 'Advanced'
      WHEN feature_name IN ('Project Management', 'File Upload') THEN 'Core'
      ELSE 'Other'
    END AS feature_tier,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM feature_adoption
)

SELECT * FROM final
    );
  
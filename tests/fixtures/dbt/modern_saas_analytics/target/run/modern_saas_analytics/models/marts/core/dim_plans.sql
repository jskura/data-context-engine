
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`dim_plans`
      
    
    

    
    OPTIONS()
    as (
      

/*
Dimension: Subscription Plans (detailed plan configuration).

Grain: One row per plan configuration
Purpose: Subscription plan details for billing and revenue analysis
*/

WITH plans_from_subscriptions AS (
  SELECT DISTINCT
    plan_id
  FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__subscriptions`
  WHERE plan_id IS NOT NULL
),

plan_details AS (
  SELECT
    plan_id,

    -- Plan name parsing
    CASE
      WHEN plan_id LIKE '%basic%' THEN 'Basic'
      WHEN plan_id LIKE '%pro%' THEN 'Pro'
      WHEN plan_id LIKE '%enterprise%' THEN 'Enterprise'
      ELSE 'Unknown'
    END AS plan_name,

    -- Plan tier
    CASE
      WHEN plan_id LIKE '%basic%' THEN 1
      WHEN plan_id LIKE '%pro%' THEN 2
      WHEN plan_id LIKE '%enterprise%' THEN 3
      ELSE 0
    END AS plan_tier_rank,

    -- Pricing
    CASE
      WHEN plan_id LIKE '%basic%monthly%' THEN 9.99
      WHEN plan_id LIKE '%pro%monthly%' THEN 29.99
      WHEN plan_id LIKE '%enterprise%monthly%' THEN 99.99
      WHEN plan_id LIKE '%basic%annual%' THEN 99.99
      WHEN plan_id LIKE '%pro%annual%' THEN 299.99
      WHEN plan_id LIKE '%enterprise%annual%' THEN 999.99
      ELSE 0
    END AS plan_price,

    -- Billing
    CASE
      WHEN plan_id LIKE '%monthly%' THEN 'Monthly'
      WHEN plan_id LIKE '%annual%' THEN 'Annual'
      ELSE 'Unknown'
    END AS billing_frequency,

    CASE
      WHEN plan_id LIKE '%monthly%' THEN 1
      WHEN plan_id LIKE '%annual%' THEN 12
      ELSE 1
    END AS billing_period_months,

    -- Features (simplified)
    CASE WHEN plan_id LIKE '%enterprise%' THEN TRUE ELSE FALSE END AS has_api_access,
    CASE WHEN plan_id LIKE '%pro%' OR plan_id LIKE '%enterprise%' THEN TRUE ELSE FALSE END AS has_advanced_reporting,
    CASE WHEN plan_id LIKE '%enterprise%' THEN TRUE ELSE FALSE END AS has_sso,
    CASE WHEN plan_id LIKE '%enterprise%' THEN TRUE ELSE FALSE END AS has_dedicated_support,

    -- Status
    TRUE AS is_active

  FROM plans_from_subscriptions
),

final AS (
  SELECT
    plan_id,
    plan_name,
    plan_tier_rank,
    plan_price,
    billing_frequency,
    billing_period_months,
    has_api_access,
    has_advanced_reporting,
    has_sso,
    has_dedicated_support,
    is_active,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM plan_details
)

SELECT * FROM final
    );
  
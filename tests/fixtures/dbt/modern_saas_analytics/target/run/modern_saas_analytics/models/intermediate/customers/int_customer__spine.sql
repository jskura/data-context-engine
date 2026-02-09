
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__spine`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Customer spine (master customer list with SCD tracking).

Grain: One row per customer per valid period
Purpose: Create Type 2 SCD for customer attributes that change over time
Key attributes tracked: segment, plan_tier, monthly_spend_tier, is_active

This is the foundation for dim_customers Type 2 SCD dimension.
*/

WITH stripe_customers AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__customers`
),

subscriptions AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__subscriptions`
),

-- Get current subscription status per customer
current_subscriptions AS (
  SELECT
    stripe_customer_id,
    MAX(subscription_status) AS current_status,
    SUM(CASE WHEN is_active THEN 1 ELSE 0 END) AS active_subscription_count,
    MAX(CASE WHEN is_active THEN subscription_created_at END) AS latest_active_since
  FROM subscriptions
  GROUP BY stripe_customer_id
),

-- Calculate MRR to determine spend tier
customer_mrr AS (
  SELECT
    s.stripe_customer_id,
    SUM(CASE
      WHEN s.plan_id LIKE '%monthly%' THEN 9.99 * s.seat_count
      WHEN s.plan_id LIKE '%annual%' THEN (99.99 * s.seat_count) / 12
      ELSE 0
    END) AS mrr_amount
  FROM subscriptions s
  WHERE s.is_active = TRUE
  GROUP BY s.stripe_customer_id
),

-- Combine to create customer spine
customer_spine AS (
  SELECT
    c.stripe_customer_id AS customer_id,
    c.billing_name AS customer_name,
    c.billing_email AS customer_email,

    -- Segment classification based on MRR
    CASE
      WHEN COALESCE(m.mrr_amount, 0) < 100 THEN 'SMB'
      WHEN COALESCE(m.mrr_amount, 0) < 1000 THEN 'Mid-Market'
      WHEN COALESCE(m.mrr_amount, 0) >= 1000 THEN 'Enterprise'
      ELSE 'Unknown'
    END AS segment,

    -- Plan tier (based on highest tier active subscription)
    CASE
      WHEN cs.active_subscription_count = 0 THEN 'Free'
      WHEN COALESCE(m.mrr_amount, 0) < 50 THEN 'Basic'
      WHEN COALESCE(m.mrr_amount, 0) < 200 THEN 'Pro'
      ELSE 'Enterprise'
    END AS plan_tier,

    -- Monthly spend tier
    CASE
      WHEN COALESCE(m.mrr_amount, 0) = 0 THEN '$0'
      WHEN COALESCE(m.mrr_amount, 0) < 100 THEN '$1-$99'
      WHEN COALESCE(m.mrr_amount, 0) < 500 THEN '$100-$499'
      WHEN COALESCE(m.mrr_amount, 0) < 1000 THEN '$500-$999'
      ELSE '$1000+'
    END AS monthly_spend_tier,

    COALESCE(m.mrr_amount, 0) AS mrr_amount,

    -- Status flags
    CASE
      WHEN cs.active_subscription_count > 0 THEN TRUE
      ELSE FALSE
    END AS is_active,

    CASE
      WHEN cs.active_subscription_count > 0 THEN FALSE
      ELSE TRUE
    END AS has_churned,

    -- Timestamps for SCD
    c.customer_created_at AS valid_from,
    CAST(NULL AS TIMESTAMP) AS valid_to,  -- NULL means current record
    TRUE AS is_current

  FROM stripe_customers c
  LEFT JOIN current_subscriptions cs ON c.stripe_customer_id = cs.stripe_customer_id
  LEFT JOIN customer_mrr m ON c.stripe_customer_id = m.stripe_customer_id
)

SELECT * FROM customer_spine
    );
  
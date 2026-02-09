
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`dim_products`
      
    
    

    
    OPTIONS()
    as (
      

/*
Dimension: Products (subscription plans and add-on modules).

Grain: One row per product/SKU
Purpose: Product catalog for subscription and usage analysis

ModernSaaS Products:
- Core Plans: Basic, Pro, Enterprise
- Add-ons: Time Tracking, Reporting, API Access
*/

WITH products AS (
  -- Since we don't have a products source table, create from subscription plans
  SELECT DISTINCT
    plan_id AS product_id,
    plan_id AS product_name
  FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__subscriptions`
  WHERE plan_id IS NOT NULL
),

product_classification AS (
  SELECT
    product_id,
    product_name,

    -- Product type
    CASE
      WHEN product_name LIKE '%basic%' THEN 'Core Plan'
      WHEN product_name LIKE '%pro%' THEN 'Core Plan'
      WHEN product_name LIKE '%enterprise%' THEN 'Core Plan'
      WHEN product_name LIKE '%time%track%' THEN 'Add-on'
      WHEN product_name LIKE '%report%' THEN 'Add-on'
      WHEN product_name LIKE '%api%' THEN 'Add-on'
      ELSE 'Other'
    END AS product_type,

    -- Product tier
    CASE
      WHEN product_name LIKE '%basic%' THEN 'Basic'
      WHEN product_name LIKE '%pro%' THEN 'Pro'
      WHEN product_name LIKE '%enterprise%' THEN 'Enterprise'
      ELSE NULL
    END AS product_tier,

    -- Pricing
    CASE
      WHEN product_name LIKE '%basic%' AND product_name LIKE '%monthly%' THEN 9.99
      WHEN product_name LIKE '%pro%' AND product_name LIKE '%monthly%' THEN 29.99
      WHEN product_name LIKE '%enterprise%' AND product_name LIKE '%monthly%' THEN 99.99
      WHEN product_name LIKE '%basic%' AND product_name LIKE '%annual%' THEN 99.99
      WHEN product_name LIKE '%pro%' AND product_name LIKE '%annual%' THEN 299.99
      WHEN product_name LIKE '%enterprise%' AND product_name LIKE '%annual%' THEN 999.99
      ELSE 0
    END AS base_price,

    -- Billing frequency
    CASE
      WHEN product_name LIKE '%monthly%' THEN 'Monthly'
      WHEN product_name LIKE '%annual%' THEN 'Annual'
      ELSE 'Unknown'
    END AS billing_frequency,

    -- Is active
    TRUE AS is_active

  FROM products
),

final AS (
  SELECT
    product_id,
    product_name,
    product_type,
    product_tier,
    base_price,
    billing_frequency,
    is_active,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM product_classification
)

SELECT * FROM final
    );
  
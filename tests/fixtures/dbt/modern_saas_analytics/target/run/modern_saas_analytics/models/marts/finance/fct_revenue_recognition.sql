
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_revenue_recognition`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Recognized Revenue (GAAP/IFRS compliant).

Grain: One row per customer per month
Purpose: Revenue recognized per accounting standards for financial reporting

THIS IS THE 5TH INTERPRETATION OF "REVENUE"
- Recognized Revenue = Revenue recognized per GAAP/IFRS
- Finance team asks "revenue" → defaults to this (accounting compliance)
- Deferred revenue amortization for annual contracts
- See also: fct_revenue (gross), fct_net_revenue, fct_mrr, fct_arr
*/

WITH mrr_history AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__mrr_history`
),

subscriptions AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__subscriptions`
),

-- Calculate recognized revenue (simplified - would be more complex in reality)
revenue_recognition AS (
  SELECT
    m.customer_id,
    m.month_date,
    m.mrr_amount,

    -- For annual contracts, revenue is deferred and recognized monthly
    -- For monthly contracts, revenue is recognized immediately
    CASE
      WHEN s.plan_id LIKE '%annual%' THEN m.mrr_amount  -- Recognize 1/12th per month
      WHEN s.plan_id LIKE '%monthly%' THEN m.mrr_amount  -- Recognize fully
      ELSE m.mrr_amount
    END AS recognized_amount,

    -- Deferred revenue (simplified)
    CASE
      WHEN s.plan_id LIKE '%annual%' THEN m.mrr_amount * 11  -- 11 months remaining
      ELSE 0
    END AS deferred_amount

  FROM mrr_history m
  LEFT JOIN subscriptions s ON m.customer_id = s.stripe_customer_id
),

customers AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`dim_customers`
),

final AS (
  SELECT
    -- Keys
    to_hex(md5(cast(coalesce(cast(r.customer_id as string), '_dbt_utils_surrogate_key_null_') || '-' || coalesce(cast(r.month_date as string), '_dbt_utils_surrogate_key_null_') as string))) AS recognition_key,
    r.customer_id,
    r.month_date,

    -- Join to customer dimension (point-in-time)
    c.customer_key,
    c.segment,
    c.plan_tier,

    -- Revenue recognition metrics
    r.recognized_amount,  -- Primary metric: GAAP-compliant recognized revenue
    r.mrr_amount AS billing_amount,
    r.deferred_amount,

    -- Variance
    r.recognized_amount - r.mrr_amount AS recognition_vs_billing_variance,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM revenue_recognition r
  LEFT JOIN customers c
    ON r.customer_id = c.customer_id
    AND CAST(r.month_date AS DATE) >= CAST(c.valid_from AS DATE)
    AND CAST(r.month_date AS DATE) < COALESCE(CAST(c.valid_to AS DATE), DATE('2099-12-31'))
)

SELECT * FROM final
    );
  

  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_net_revenue`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Net Revenue (daily grain).

Grain: One row per customer per day with revenue
Purpose: Net revenue after returns, discounts, and credits

THIS IS ANOTHER INTERPRETATION OF "REVENUE"
- Net Revenue = Gross Revenue - Refunds - Discounts - Credits
- More accurate for financial analysis than gross
- See also: fct_revenue (gross), fct_mrr, fct_arr, fct_revenue_recognition
*/

WITH daily_revenue AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_revenue__daily`
),

customers AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`analytics`.`dim_customers`
),

final AS (
  SELECT
    -- Keys
    to_hex(md5(cast(coalesce(cast(dr.customer_id as string), '_dbt_utils_surrogate_key_null_') || '-' || coalesce(cast(dr.revenue_date as string), '_dbt_utils_surrogate_key_null_') as string))) AS net_revenue_key,
    dr.customer_id,
    dr.revenue_date,
    dr.subscription_id,

    -- Join to customer dimension
    c.customer_key,
    c.segment,
    c.plan_tier,

    -- Revenue amounts
    dr.net_revenue AS net_amount,  -- Primary metric: gross - refunds
    dr.gross_revenue AS gross_amount,
    dr.refund_amount,

    -- Adjustments
    dr.gross_revenue - dr.net_revenue AS total_adjustments,

    -- Counts
    dr.invoice_count,
    dr.refund_count,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM daily_revenue dr
  LEFT JOIN customers c
    ON dr.customer_id = c.customer_id
    AND c.is_current = TRUE
)

SELECT * FROM final
    );
  
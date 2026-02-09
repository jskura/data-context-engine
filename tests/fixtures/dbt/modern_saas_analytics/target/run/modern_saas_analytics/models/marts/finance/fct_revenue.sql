
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_revenue`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Gross Revenue (daily grain).

Grain: One row per customer per day with revenue
Purpose: Gross revenue before any deductions (returns, discounts, credits)

THIS IS ONE INTERPRETATION OF "REVENUE"
- Product team asks "revenue" → defaults to this (top-line impact)
- Gross Revenue = Invoice amount before any adjustments
- See also: fct_net_revenue, fct_mrr, fct_arr, fct_revenue_recognition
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
    to_hex(md5(cast(coalesce(cast(dr.customer_id as string), '_dbt_utils_surrogate_key_null_') || '-' || coalesce(cast(dr.revenue_date as string), '_dbt_utils_surrogate_key_null_') as string))) AS revenue_key,
    dr.customer_id,
    dr.revenue_date,
    dr.subscription_id,

    -- Join to customer dimension (use current record)
    c.customer_key,
    c.segment,
    c.plan_tier,

    -- Revenue amounts
    dr.gross_revenue AS gross_amount,  -- This is the primary metric for this table
    dr.invoice_count,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM daily_revenue dr
  LEFT JOIN customers c
    ON dr.customer_id = c.customer_id
    AND c.is_current = TRUE  -- Use current customer attributes
)

SELECT * FROM final
    );
  
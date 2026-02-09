
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`rpt_revenue_waterfall`
      
    
    

    
    OPTIONS()
    as (
      

/*
Report: Revenue Waterfall (ARR movement analysis).

Grain: Monthly summary of ARR changes
Purpose: Explain month-over-month ARR changes by type (New, Expansion, Contraction, Churn)

This is the classic SaaS revenue waterfall showing:
Starting ARR + New + Expansion - Contraction - Churn = Ending ARR
*/

WITH arr_movements AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_arr__movements`
),

monthly_waterfall AS (
  SELECT
    month_date,

    -- Beginning ARR (from previous month ending)
    LAG(SUM(current_arr)) OVER (ORDER BY month_date) AS beginning_arr,

    -- ARR changes by type
    SUM(CASE WHEN movement_type = 'New' THEN arr_change ELSE 0 END) AS new_arr,
    SUM(CASE WHEN movement_type = 'Expansion' THEN arr_change ELSE 0 END) AS expansion_arr,
    SUM(CASE WHEN movement_type = 'Contraction' THEN arr_change ELSE 0 END) AS contraction_arr,
    SUM(CASE WHEN movement_type = 'Churn' THEN ABS(arr_change) ELSE 0 END) AS churn_arr,

    -- Ending ARR
    SUM(current_arr) AS ending_arr,

    -- Customer counts by movement type
    COUNT(DISTINCT CASE WHEN movement_type = 'New' THEN customer_id END) AS new_customers,
    COUNT(DISTINCT CASE WHEN movement_type = 'Expansion' THEN customer_id END) AS expansion_customers,
    COUNT(DISTINCT CASE WHEN movement_type = 'Contraction' THEN customer_id END) AS contraction_customers,
    COUNT(DISTINCT CASE WHEN movement_type = 'Churn' THEN customer_id END) AS churned_customers,
    COUNT(DISTINCT CASE WHEN movement_type = 'Flat' THEN customer_id END) AS flat_customers

  FROM arr_movements
  GROUP BY month_date
),

waterfall_with_calculations AS (
  SELECT
    month_date,

    -- ARR metrics
    beginning_arr,
    new_arr,
    expansion_arr,
    contraction_arr,
    churn_arr,
    ending_arr,

    -- Calculated: Net New ARR
    new_arr + expansion_arr AS gross_new_arr,
    contraction_arr + churn_arr AS gross_churn_arr,
    new_arr + expansion_arr + contraction_arr - churn_arr AS net_new_arr,

    -- Growth rates
    CASE
      WHEN beginning_arr > 0 THEN ROUND((new_arr + expansion_arr + contraction_arr - churn_arr) / beginning_arr, 4)
      ELSE NULL
    END AS growth_rate,

    CASE
      WHEN beginning_arr > 0 THEN ROUND((contraction_arr + churn_arr) / beginning_arr, 4)
      ELSE NULL
    END AS churn_rate,

    -- Customer counts
    new_customers,
    expansion_customers,
    contraction_customers,
    churned_customers,
    flat_customers,
    new_customers + expansion_customers + contraction_customers + churned_customers + flat_customers AS total_customers

  FROM monthly_waterfall
),

final AS (
  SELECT
    *,
    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at
  FROM waterfall_with_calculations
  WHERE beginning_arr IS NOT NULL  -- Skip first month (no previous period)
)

SELECT * FROM final
    );
  
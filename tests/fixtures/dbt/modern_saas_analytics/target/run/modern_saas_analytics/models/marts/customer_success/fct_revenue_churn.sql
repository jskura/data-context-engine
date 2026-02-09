
  
    

    create or replace table `jsk-dataplex-demo-380508`.`analytics`.`fct_revenue_churn`
      
    
    

    
    OPTIONS()
    as (
      

/*
Fact: Revenue Churn Metrics.

Grain: One row per month (aggregate metrics)
Purpose: Track revenue churn and retention metrics

THIS DEMONSTRATES "CHURN" AMBIGUITY:
- Revenue Churn = MRR/ARR lost (this table)
- Logo Churn = Customer count lost (see fct_churn)
- Net Revenue Churn = Revenue churn - expansion (calculated here)
*/

WITH arr_movements AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_arr__movements`
),

monthly_churn_metrics AS (
  SELECT
    month_date,

    -- Beginning metrics
    LAG(SUM(current_arr)) OVER (ORDER BY month_date) AS beginning_arr,
    LAG(COUNT(DISTINCT customer_id)) OVER (ORDER BY month_date) AS beginning_customer_count,

    -- Churn metrics (lost revenue)
    SUM(CASE WHEN movement_type = 'Churn' THEN ABS(arr_change) ELSE 0 END) AS gross_revenue_churn,
    SUM(CASE WHEN movement_type = 'Contraction' THEN ABS(arr_change) ELSE 0 END) AS contraction_arr,

    -- Expansion metrics (gained revenue from existing)
    SUM(CASE WHEN movement_type = 'Expansion' THEN arr_change ELSE 0 END) AS expansion_arr,

    -- Customer churn count
    COUNT(DISTINCT CASE WHEN movement_type = 'Churn' THEN customer_id END) AS churned_customers,

    -- Total customers at end of period
    COUNT(DISTINCT customer_id) AS ending_customer_count

  FROM arr_movements
  GROUP BY month_date
),

churn_with_calculations AS (
  SELECT
    month_date,

    -- ARR metrics
    beginning_arr,
    gross_revenue_churn,
    contraction_arr,
    expansion_arr,

    -- Net revenue churn (churn + contraction - expansion)
    gross_revenue_churn + contraction_arr - expansion_arr AS net_revenue_churn,

    -- Churn rates
    CASE
      WHEN beginning_arr > 0 THEN ROUND(gross_revenue_churn / beginning_arr, 4)
      ELSE NULL
    END AS gross_revenue_churn_rate,

    CASE
      WHEN beginning_arr > 0 THEN ROUND((gross_revenue_churn + contraction_arr) / beginning_arr, 4)
      ELSE NULL
    END AS total_revenue_churn_rate,

    CASE
      WHEN beginning_arr > 0 THEN ROUND((gross_revenue_churn + contraction_arr - expansion_arr) / beginning_arr, 4)
      ELSE NULL
    END AS net_revenue_churn_rate,

    -- Customer metrics
    beginning_customer_count,
    churned_customers,
    ending_customer_count,

    -- Logo churn rate
    CASE
      WHEN beginning_customer_count > 0 THEN ROUND(churned_customers / beginning_customer_count, 4)
      ELSE NULL
    END AS logo_churn_rate,

    -- Net Dollar Retention (NDR)
    CASE
      WHEN beginning_arr > 0 THEN ROUND((beginning_arr - gross_revenue_churn - contraction_arr + expansion_arr) / beginning_arr, 4)
      ELSE NULL
    END AS net_dollar_retention

  FROM monthly_churn_metrics
  WHERE beginning_arr IS NOT NULL  -- Skip first month
),

final AS (
  SELECT
    to_hex(md5(cast(coalesce(cast(month_date as string), '_dbt_utils_surrogate_key_null_') as string))) AS revenue_churn_key,
    *,
    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at
  FROM churn_with_calculations
)

SELECT * FROM final
    );
  
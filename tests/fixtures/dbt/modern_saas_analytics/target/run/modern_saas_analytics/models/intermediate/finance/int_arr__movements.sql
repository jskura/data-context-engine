
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_arr__movements`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: ARR movements (new, expansion, contraction, churn).

Grain: One row per customer per month with ARR change classification
Purpose: Track ARR changes for waterfall analysis
*/

WITH mrr_history AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`intermediate`.`int_customer__mrr_history`
),

-- Calculate month-over-month changes
mrr_changes AS (
  SELECT
    customer_id,
    month_date,
    mrr_amount AS current_mrr,
    LAG(mrr_amount) OVER (PARTITION BY customer_id ORDER BY month_date) AS prior_mrr,
    mrr_amount - LAG(mrr_amount) OVER (PARTITION BY customer_id ORDER BY month_date) AS mrr_change,

    -- Is this the first month for this customer?
    CASE
      WHEN LAG(mrr_amount) OVER (PARTITION BY customer_id ORDER BY month_date) IS NULL THEN TRUE
      ELSE FALSE
    END AS is_new_customer

  FROM mrr_history
),

-- Classify ARR movements
arr_movements AS (
  SELECT
    customer_id,
    month_date,
    current_mrr,
    prior_mrr,
    mrr_change,
    current_mrr * 12 AS current_arr,
    COALESCE(prior_mrr, 0) * 12 AS prior_arr,
    mrr_change * 12 AS arr_change,

    -- Movement classification
    CASE
      WHEN is_new_customer = TRUE THEN 'New'
      WHEN prior_mrr > 0 AND current_mrr = 0 THEN 'Churn'
      WHEN current_mrr > prior_mrr THEN 'Expansion'
      WHEN current_mrr < prior_mrr THEN 'Contraction'
      WHEN current_mrr = prior_mrr THEN 'Flat'
      ELSE 'Unknown'
    END AS movement_type,

    -- Amount buckets
    CASE
      WHEN ABS(mrr_change * 12) < 100 THEN '$0-$99'
      WHEN ABS(mrr_change * 12) < 500 THEN '$100-$499'
      WHEN ABS(mrr_change * 12) < 1000 THEN '$500-$999'
      ELSE '$1000+'
    END AS arr_change_bucket

  FROM mrr_changes
)

SELECT * FROM arr_movements
    );
  
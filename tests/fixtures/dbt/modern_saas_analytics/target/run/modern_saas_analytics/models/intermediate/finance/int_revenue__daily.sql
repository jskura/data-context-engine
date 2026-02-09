
  
    

    create or replace table `jsk-dataplex-demo-380508`.`intermediate`.`int_revenue__daily`
      
    
    

    
    OPTIONS()
    as (
      

/*
Intermediate: Daily revenue rollup.

Grain: One row per customer per day
Purpose: Daily granularity revenue for flexible aggregation
*/

WITH invoices AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__invoices`
),

charges AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__charges`
),

-- Join invoices with successful charges
invoice_charges AS (
  SELECT
    i.invoice_id,
    i.stripe_customer_id AS customer_id,
    i.subscription_id,
    i.invoice_date,
    i.invoice_paid_at,

    -- Amounts
    i.invoice_amount_due AS gross_amount,
    c.charge_amount AS paid_amount,

    -- Flags
    i.is_paid,
    c.is_refunded

  FROM invoices i
  LEFT JOIN charges c ON i.invoice_id = c.invoice_id
  WHERE c.is_paid = TRUE  -- Only successful payments
),

-- Aggregate to daily level
daily_revenue AS (
  SELECT
    customer_id,
    DATE(invoice_paid_at) AS revenue_date,
    subscription_id,

    -- Revenue amounts
    SUM(gross_amount) AS gross_revenue,
    SUM(CASE WHEN is_refunded = FALSE THEN paid_amount ELSE 0 END) AS net_revenue,
    SUM(CASE WHEN is_refunded = TRUE THEN paid_amount ELSE 0 END) AS refund_amount,

    -- Counts
    COUNT(DISTINCT invoice_id) AS invoice_count,
    SUM(CASE WHEN is_refunded THEN 1 ELSE 0 END) AS refund_count

  FROM invoice_charges
  WHERE invoice_paid_at IS NOT NULL
  GROUP BY customer_id, DATE(invoice_paid_at), subscription_id
)

SELECT * FROM daily_revenue
    );
  
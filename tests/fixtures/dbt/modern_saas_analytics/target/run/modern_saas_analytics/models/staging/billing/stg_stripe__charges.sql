

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__charges`
  OPTIONS()
  as 

/*
Staging model for Stripe charges (payment transactions).

Source: Stripe Billing
Grain: One row per charge transaction
Purpose: Track individual payment transactions and refunds
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`stripe`.`charges`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS charge_id,

    -- Foreign Keys
    customer_id AS stripe_customer_id,
    invoice_id,

    -- Charge details
    amount / 100.0 AS charge_amount,  -- Convert cents to dollars
    currency,
    status AS charge_status,

    -- Payment flags
    paid AS is_paid,
    refunded AS is_refunded,

    -- Derived status
    CASE
      WHEN paid = TRUE AND refunded = FALSE THEN 'Successful'
      WHEN refunded = TRUE THEN 'Refunded'
      WHEN status = 'failed' THEN 'Failed'
      WHEN status = 'pending' THEN 'Pending'
      ELSE 'Unknown'
    END AS payment_outcome,

    -- Timestamps
    created AS charge_created_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


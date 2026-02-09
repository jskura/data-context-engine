

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__invoices`
  OPTIONS()
  as 

/*
Staging model for Stripe invoices.

Source: Stripe Billing
Grain: One row per invoice
Purpose: Track invoicing and payment collection
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`stripe`.`invoices`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS invoice_id,

    -- Foreign Keys
    customer_id AS stripe_customer_id,
    subscription_id,

    -- Invoice amounts (in cents, converted to dollars)
    amount_due / 100.0 AS invoice_amount_due,
    amount_paid / 100.0 AS invoice_amount_paid,
    amount_remaining / 100.0 AS invoice_amount_remaining,

    -- Invoice status
    status AS invoice_status,

    -- Derived flags
    CASE
      WHEN status = 'paid' THEN TRUE
      ELSE FALSE
    END AS is_paid,

    CASE
      WHEN status IN ('void', 'uncollectible') THEN TRUE
      ELSE FALSE
    END AS is_bad_debt,

    -- Dates
    invoice_date,
    due_date,
    paid_at AS invoice_paid_at,

    -- Timestamps
    created AS invoice_created_at,
    updated AS invoice_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


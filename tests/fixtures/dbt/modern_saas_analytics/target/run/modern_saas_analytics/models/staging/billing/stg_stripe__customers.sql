

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__customers`
  OPTIONS()
  as 

/*
Staging model for Stripe customers (billing entities).

Source: Stripe Billing
Grain: One row per Stripe customer (billing account)
Purpose: Clean and standardize billing customer data

Note: A "customer" in Stripe is a billing account, which may differ from
      a "user" (product usage) or "account" (organization in Salesforce)
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`stripe`.`customers`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS stripe_customer_id,

    -- Customer attributes
    email AS billing_email,
    name AS billing_name,
    description AS customer_description,
    delinquent AS is_delinquent,

    -- Timestamps
    created AS customer_created_at,
    updated AS customer_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


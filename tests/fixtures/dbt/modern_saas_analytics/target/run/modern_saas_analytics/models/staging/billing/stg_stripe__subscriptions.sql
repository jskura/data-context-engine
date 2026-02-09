

  create or replace view `jsk-dataplex-demo-380508`.`staging`.`stg_stripe__subscriptions`
  OPTIONS()
  as 

/*
Staging model for Stripe subscriptions.

Source: Stripe Billing
Grain: One row per subscription
Purpose: Track subscription lifecycle events and status changes
*/

WITH source AS (
  SELECT * FROM `jsk-dataplex-demo-380508`.`stripe`.`subscriptions`
),

renamed AS (
  SELECT
    -- Primary Key
    id AS subscription_id,

    -- Foreign Keys
    customer_id AS stripe_customer_id,
    plan_id,

    -- Subscription attributes
    status AS subscription_status,
    quantity AS seat_count,
    current_period_start AS period_start_date,
    current_period_end AS period_end_date,
    cancel_at_period_end AS will_cancel_at_period_end,
    canceled_at AS subscription_canceled_at,

    -- Derived flags
    CASE
      WHEN status = 'active' THEN TRUE
      ELSE FALSE
    END AS is_active,

    CASE
      WHEN status IN ('canceled', 'unpaid') THEN TRUE
      ELSE FALSE
    END AS is_churned,

    -- Timestamps
    created AS subscription_created_at,
    updated AS subscription_updated_at,

    -- Audit
    CURRENT_TIMESTAMP() AS _stg_loaded_at

  FROM source
)

SELECT * FROM renamed;


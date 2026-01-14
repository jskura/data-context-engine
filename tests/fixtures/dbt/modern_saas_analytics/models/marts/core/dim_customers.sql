{{
  config(
    materialized='incremental',
    unique_key='customer_key',
    on_schema_change='fail',
    tags=['mart', 'core', 'dimension', 'type2_scd']
  )
}}

/*
Dimension: Customers (Type 2 SCD - Slowly Changing Dimension).

Grain: One row per customer per valid time period
Purpose: Track historical customer attributes for point-in-time analysis

Type 2 SCD Attributes (tracked historically):
- segment (SMB → Enterprise upgrades)
- plan_tier (Basic → Pro → Enterprise)
- monthly_spend_tier
- is_active status

Usage Example:
  "What was customer segment distribution in Q1 2024?"
  Must join on date BETWEEN valid_from AND valid_to to get historical segment
*/

WITH customer_spine AS (
  SELECT * FROM {{ ref('int_customer__spine') }}
),

final AS (
  SELECT
    -- Surrogate key (customer_id + valid_from creates unique key)
    {{ dbt_utils.generate_surrogate_key(['customer_id', 'valid_from']) }} AS customer_key,

    -- Natural key
    customer_id,

    -- Customer attributes
    customer_name,
    customer_email,

    -- Type 2 SCD attributes (these can change over time)
    segment,
    plan_tier,
    monthly_spend_tier,
    mrr_amount,

    -- Status flags
    is_active,
    has_churned,

    -- SCD metadata
    valid_from,
    valid_to,
    is_current,

    -- Audit
    CURRENT_TIMESTAMP() AS _loaded_at

  FROM customer_spine
)

SELECT * FROM final

{% if is_incremental() %}
-- Only load new or updated records
WHERE valid_from > (SELECT MAX(valid_from) FROM {{ this }})
{% endif %}

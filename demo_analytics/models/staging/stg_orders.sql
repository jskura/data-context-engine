{{
  config(
    materialized='view',
    tags=['staging', 'orders'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'orders'
    }
  )
}}

/*
Staging model for orders.

Purpose:
  - Clean and standardize order data from raw source
  - Add status flags for easier filtering
  - Extract date components for time-based analysis
  - Calculate order metrics

Lineage:
  - Depends on: demo_raw.orders (source)
  - Used by: int_customer_orders, int_daily_revenue, fct_orders, fct_revenue
*/

with source as (
    select * from {{ source('demo_raw', 'orders') }}
),

transformed as (
    select
        -- Primary key
        order_id,

        -- Foreign keys
        customer_id,

        -- Dates
        order_date,
        order_timestamp,

        -- Financial metrics
        total_amount,
        discount_amount,
        tax_amount,
        shipping_amount,
        net_amount,

        -- Status
        status,

        -- Derived: Status flags
        case when status = 'delivered' then true else false end as is_completed,
        case when status = 'cancelled' then true else false end as is_cancelled,
        case when status = 'refunded' then true else false end as is_refunded,

        -- Order attributes
        payment_method,
        shipping_method,
        billing_country,
        shipping_country,
        channel,

        -- Promotional
        promo_code,
        case when promo_code is not null then true else false end as has_promo,

        -- Derived: Date components for filtering
        extract(year from order_date) as order_year,
        extract(month from order_date) as order_month,
        extract(day from order_date) as order_day,
        format_date('%Y-%m', order_date) as order_month_key,

        -- Timestamps
        created_at,
        updated_at,

        -- Metadata
        current_timestamp() as _dbt_loaded_at

    from source
    where order_id is not null
)

select * from transformed

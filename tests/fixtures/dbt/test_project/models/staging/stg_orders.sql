{{
  config(
    materialized='view',
    tags=['staging', 'orders'],
    meta={
      'owner': 'ContextEngine Test Suite',
      'layer': 'staging',
      'data_classification': 'test_data'
    }
  )
}}

/*
Staging model for orders.

Purpose:
  - Clean and standardize order data from raw source
  - Add calculated fields for order analysis
  - Establish clear lineage to customers and products

Lineage:
  - Depends on: test_analytics.orders (source)
  - Used by: order_summary (mart)
  - References: customers, products (via foreign keys)

Tests:
  - Validates referential integrity to customers and products
  - Ensures no negative amounts
*/

with source as (
  select * from {{ source('test_analytics', 'orders') }}
),

transformed as (
  select
    -- Primary key
    order_id,

    -- Foreign keys
    customer_id,
    product_id,

    -- Order attributes
    order_date,
    amount,
    status,

    -- Derived fields
    case
      when status = 'completed' then amount
      else 0
    end as completed_amount,

    case
      when status = 'cancelled' then 1
      else 0
    end as is_cancelled,

    case
      when status = 'pending' then 1
      else 0
    end as is_pending,

    -- Date attributes (for easier filtering)
    extract(year from order_date) as order_year,
    extract(month from order_date) as order_month,
    extract(day from order_date) as order_day,
    format_date('%Y-%m', order_date) as order_month_key,

    -- Metadata
    current_timestamp() as _dbt_loaded_at

  from source
)

select * from transformed

/*
Column Descriptions:
  - order_id: Unique order identifier (PK)
  - customer_id: Reference to customer (FK)
  - product_id: Reference to product (FK)
  - order_date: Date order was placed
  - amount: Order amount in USD
  - status: Order status (completed/pending/cancelled)
  - completed_amount: Amount if completed, 0 otherwise
  - is_cancelled: 1 if cancelled, 0 otherwise
  - is_pending: 1 if pending, 0 otherwise
  - order_year/month/day: Date components for filtering
  - order_month_key: YYYY-MM format for grouping
  - _dbt_loaded_at: When this record was loaded by dbt
*/

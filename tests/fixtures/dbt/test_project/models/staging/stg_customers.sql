{{
  config(
    materialized='view',
    tags=['staging', 'customers'],
    meta={
      'owner': 'ContextEngine Test Suite',
      'layer': 'staging',
      'data_classification': 'test_data'
    }
  )
}}

/*
Staging model for customers.

Purpose:
  - Clean and standardize customer data from raw source
  - Add derived fields for easier downstream consumption
  - Apply consistent naming conventions

Lineage:
  - Depends on: test_analytics.customers (source)
  - Used by: customer_metrics (mart)

Tests:
  - Validates PII handling
  - Ensures data quality on core customer attributes
*/

with source as (
  select * from {{ source('test_analytics', 'customers') }}
),

transformed as (
  select
    -- Primary key
    customer_id,

    -- Customer attributes
    customer_name,
    email,
    signup_date,
    country,

    -- Metrics
    total_orders,
    lifetime_value,

    -- Derived fields
    upper(country) as country_code,
    case
      when lifetime_value >= 1000 then 'High Value'
      when lifetime_value >= 500 then 'Medium Value'
      else 'Low Value'
    end as customer_segment,

    -- Metadata
    current_timestamp() as _dbt_loaded_at

  from source
)

select * from transformed

/*
Column Descriptions:
  - customer_id: Unique customer identifier (PK)
  - customer_name: Full name of customer
  - email: Email address (PII - handle with care)
  - signup_date: Date customer signed up
  - country: Customer country
  - total_orders: Number of orders placed
  - lifetime_value: Total revenue from customer
  - country_code: Uppercase country code (derived)
  - customer_segment: Value segment (High/Medium/Low)
  - _dbt_loaded_at: When this record was loaded by dbt
*/

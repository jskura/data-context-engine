{{
  config(
    materialized='view',
    tags=['staging', 'customers', 'pii'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'staging',
      'domain': 'customer',
      'contains_pii': true
    }
  )
}}

/*
Staging model for customers.

Purpose:
  - Clean and standardize customer data from raw source
  - Add derived fields for customer segmentation
  - Apply consistent naming conventions
  - Preserve all source columns

Lineage:
  - Depends on: demo_raw.customers (source)
  - Used by: int_customer_orders, int_customer_lifetime, dim_customers
*/

with source as (
    select * from {{ source('demo_raw', 'customers') }}
),

transformed as (
    select
        -- Primary key
        customer_id,

        -- PII fields
        email,
        first_name,
        last_name,
        full_name,
        phone,

        -- Geographic dimensions
        region,
        country,

        -- Business dimensions
        segment,
        industry,
        company_name,
        company_size,

        -- Revenue metrics
        arr_amount,

        -- Derived: Customer tier based on ARR
        case
            when arr_amount >= 100000 then 'platinum'
            when arr_amount >= 25000 then 'gold'
            when arr_amount >= 1000 then 'silver'
            else 'bronze'
        end as customer_tier,

        -- Status flags
        is_active,

        -- Referral tracking
        lead_source,
        referral_code,
        case
            when referral_code is not null then true
            else false
        end as is_referred,

        -- Dates
        signup_date,
        created_at,
        updated_at,

        -- Metadata
        current_timestamp() as _dbt_loaded_at

    from source
    where customer_id is not null
)

select * from transformed

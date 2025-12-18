{{
    config(
        materialized='view',
        description='Staged customer data with standardized column names and data types'
    )
}}

/*
    Staging model for customer data.

    Purpose:
    - Rename columns to snake_case convention
    - Cast data types appropriately
    - Add derived fields for downstream use

    Grain: One row per customer
*/

with source as (
    select * from {{ source('raw', 'customers') }}
),

renamed as (
    select
        -- Primary key
        customer_id,

        -- Contact information
        email,
        first_name,
        last_name,
        phone,

        -- Address
        address_line1,
        city,
        state,
        postal_code,
        country,

        -- Demographics
        date_of_birth,

        -- Preferences
        preferred_language,
        marketing_opt_in,
        is_active,

        -- Timestamps
        created_at as customer_created_at,
        updated_at as customer_updated_at,

        -- Derived fields
        concat(first_name, ' ', last_name) as full_name,
        date(created_at) as signup_date,
        concat(city, ', ', state) as location,

        -- Age calculation (if date_of_birth is available)
        case
            when date_of_birth is not null
            then date_diff(current_date(), date(date_of_birth), year)
            else null
        end as customer_age,

        -- Data quality
        case
            when email is not null and email like '%@%.%' then true
            else false
        end as has_valid_email

    from source
)

select * from renamed

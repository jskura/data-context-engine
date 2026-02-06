{{
    config(
        materialized='view',
        description='Staged order headers with status categorization and date dimensions'
    )
}}

/*
    Staging model for order header data.

    Purpose:
    - Standardize order information
    - Add order status categorization
    - Extract date dimensions for analysis

    Grain: One row per order
*/

with source as (
    select * from {{ source('raw', 'orders') }}
),

staged as (
    select
        -- Primary key
        order_id,

        -- Foreign keys
        customer_id,

        -- Order details
        order_status,
        payment_method,
        shipping_method,

        -- Order status categorization
        case
            when order_status in ('pending', 'confirmed') then 'Processing'
            when order_status in ('shipped') then 'In Transit'
            when order_status in ('delivered') then 'Completed'
            when order_status in ('cancelled', 'refunded') then 'Cancelled'
            else 'Unknown'
        end as order_status_category,

        -- Is order completed?
        order_status = 'delivered' as is_completed,
        order_status in ('cancelled', 'refunded') as is_cancelled,

        -- Financial amounts
        subtotal,
        tax_amount,
        shipping_amount,
        discount_amount,
        total_amount,

        -- Discount analysis
        case
            when discount_amount > 0 then true
            else false
        end as has_discount,
        case
            when subtotal > 0 then round(discount_amount / subtotal * 100, 2)
            else 0
        end as discount_pct,

        -- Date dimensions (from order_timestamp)
        date(order_timestamp) as order_date,
        extract(year from order_timestamp) as order_year,
        extract(month from order_timestamp) as order_month,
        extract(quarter from order_timestamp) as order_quarter,
        extract(dayofweek from order_timestamp) as order_day_of_week,
        format_date('%A', date(order_timestamp)) as order_day_name,

        -- Timestamps
        order_timestamp,
        created_at as order_created_at,
        updated_at as order_updated_at

    from source
)

select * from staged

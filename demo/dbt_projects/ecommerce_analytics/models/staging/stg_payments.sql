{{
    config(
        materialized='view',
        description='Staged payment transactions'
    )
}}

/*
    Staging model for payment transactions.

    Grain: One row per payment attempt
*/

with source as (
    select * from {{ source('raw', 'payments') }}
),

staged as (
    select
        payment_id,
        order_id,
        payment_method,
        payment_amount,
        payment_status,
        payment_date,
        processor_reference,
        created_at,
        updated_at,

        -- Status flags
        payment_status = 'completed' as is_successful,
        payment_status = 'failed' as is_failed,
        payment_status = 'refunded' as is_refunded,
        payment_status = 'pending' as is_pending

    from source
)

select * from staged

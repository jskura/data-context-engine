{{
    config(
        materialized='view',
        description='Staged marketing touchpoint events'
    )
}}

/*
    Staging model for marketing events.

    Grain: One row per marketing event
*/

with source as (
    select * from {{ source('raw', 'marketing_events') }}
),

staged as (
    select
        event_id,
        customer_id,
        campaign_id,
        event_type,
        event_timestamp,
        device_type,
        created_at,

        -- Derived fields
        date(event_timestamp) as event_date,
        extract(hour from event_timestamp) as event_hour,

        -- Event type flags
        event_type = 'impression' as is_impression,
        event_type = 'click' as is_click,
        event_type = 'conversion' as is_conversion

    from source
)

select * from staged

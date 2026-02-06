{{
    config(
        materialized='view',
        description='Staged marketing campaign definitions'
    )
}}

/*
    Staging model for marketing campaigns.

    Grain: One row per campaign
*/

with source as (
    select * from {{ source('raw', 'marketing_campaigns') }}
),

staged as (
    select
        campaign_id,
        campaign_name,
        channel,
        start_date,
        end_date,
        budget,
        target_audience,
        campaign_status,
        created_at,
        updated_at,

        -- Derived fields
        date_diff(end_date, start_date, day) as campaign_duration_days,

        -- Campaign phase based on dates (overrides stored status for analysis)
        case
            when current_date() between start_date and end_date then 'Running'
            when current_date() < start_date then 'Scheduled'
            else 'Ended'
        end as campaign_phase

    from source
)

select * from staged

{{
    config(
        materialized='table',
        description='Marketing campaign performance metrics with attribution',
        tags=['marketing', 'reporting']
    )
}}

/*
    Marketing: Campaign Performance

    Aggregated campaign performance metrics including reach, engagement,
    and conversion attribution.

    **Business Use Cases**:
    - Campaign ROI analysis
    - Channel effectiveness
    - Budget allocation
    - Marketing optimization

    Grain: One row per campaign
*/

with campaigns as (
    select * from {{ ref('stg_marketing_campaigns') }}
),

events as (
    select * from {{ ref('stg_marketing_events') }}
),

event_summary as (
    select
        campaign_id,
        count(*) as total_events,
        countif(is_impression) as impressions,
        countif(is_click) as clicks,
        countif(is_conversion) as conversions,
        count(distinct customer_id) as unique_customers_reached
    from events
    group by 1
),

final as (
    select
        c.campaign_id,
        c.campaign_name,
        c.channel,
        c.start_date,
        c.end_date,
        c.campaign_status,
        c.campaign_duration_days,
        c.budget,
        c.target_audience,

        -- Engagement metrics
        coalesce(e.impressions, 0) as impressions,
        coalesce(e.clicks, 0) as clicks,
        coalesce(e.conversions, 0) as conversions,
        coalesce(e.unique_customers_reached, 0) as unique_customers_reached,

        -- Conversion funnel rates
        case
            when e.impressions > 0 then round(e.clicks / e.impressions * 100, 2)
            else 0
        end as click_through_rate,

        case
            when e.clicks > 0 then round(e.conversions / e.clicks * 100, 2)
            else 0
        end as conversion_rate,

        -- Cost metrics
        case
            when e.impressions > 0 then round(c.budget / e.impressions * 1000, 2)
            else 0
        end as cpm,  -- Cost per mille (1000 impressions)

        case
            when e.clicks > 0 then round(c.budget / e.clicks, 2)
            else 0
        end as cpc,  -- Cost per click

        case
            when e.conversions > 0 then round(c.budget / e.conversions, 2)
            else 0
        end as cpa,  -- Cost per acquisition

        -- Budget utilization (placeholder - would need spend data)
        c.budget as allocated_budget,

        current_timestamp() as dbt_updated_at

    from campaigns c
    left join event_summary e on c.campaign_id = e.campaign_id
)

select * from final

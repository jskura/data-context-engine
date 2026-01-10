{{
  config(
    materialized='table',
    schema='marts_finance',
    tags=['finance', 'fact', 'revenue'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'marts',
      'domain': 'finance'
    }
  )
}}

/*
Revenue Fact Table

Purpose:
  - Daily revenue aggregations for financial reporting
  - Channel breakdown analysis
  - Trend analysis with week-over-week metrics
  - Running totals for cumulative analysis

Lineage:
  - Depends on: int_daily_revenue
  - Used by: Revenue dashboards, financial reports

Grain: One row per day
*/

with daily_revenue as (
    select * from {{ ref('int_daily_revenue') }}
),

with_window_functions as (
    select
        revenue_date,
        cast(format_date('%Y%m%d', revenue_date) as int64) as revenue_date_key,

        -- Order metrics
        order_count,
        unique_customers,

        -- Revenue metrics
        gross_revenue,
        total_discounts,
        total_tax,
        total_shipping,
        gross_revenue - total_discounts as net_revenue,

        -- Channel breakdown
        web_revenue,
        mobile_revenue,
        store_revenue,
        other_revenue,

        -- Average metrics
        avg_order_value,
        orders_with_promo,

        -- Window functions for trend analysis
        sum(gross_revenue) over (
            order by revenue_date
            rows unbounded preceding
        ) as cumulative_revenue,

        lag(gross_revenue, 7) over (
            order by revenue_date
        ) as revenue_7_days_ago,

        safe_divide(
            gross_revenue - lag(gross_revenue, 7) over (order by revenue_date),
            lag(gross_revenue, 7) over (order by revenue_date)
        ) as wow_growth_rate,

        -- Metadata
        current_timestamp() as dbt_updated_at

    from daily_revenue
)

select * from with_window_functions
order by revenue_date

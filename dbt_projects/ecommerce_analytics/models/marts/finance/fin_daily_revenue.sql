{{
    config(
        materialized='table',
        description='Daily revenue summary for financial reporting',
        tags=['finance', 'reporting'],
        partition_by={
            'field': 'report_date',
            'data_type': 'date',
            'granularity': 'month'
        }
    )
}}

/*
    Finance: Daily Revenue Summary

    Aggregated daily financial metrics for revenue reporting and forecasting.

    **Business Use Cases**:
    - Daily revenue tracking
    - Financial reporting
    - Trend analysis
    - Budget vs actual

    Grain: One row per day
*/

with orders as (
    select * from {{ ref('fct_orders') }}
    where is_completed = true
),

daily_summary as (
    select
        order_date as report_date,

        -- Order counts
        count(distinct order_id) as total_orders,
        count(distinct customer_id) as unique_customers,

        -- Revenue metrics
        sum(total_amount) as gross_revenue,
        sum(discount_amount) as total_discounts,
        sum(total_amount - discount_amount) as net_revenue,
        sum(tax_amount) as total_tax,
        sum(shipping_amount) as total_shipping,

        -- Profitability
        sum(total_cogs) as total_cogs,
        sum(gross_profit) as gross_profit,

        -- Order composition
        sum(total_items) as total_items_sold,
        avg(total_amount) as avg_order_value,
        avg(total_items) as avg_items_per_order,

        -- Payment breakdown
        sum(case when payment_method = 'credit_card' then total_amount else 0 end) as credit_card_revenue,
        sum(case when payment_method = 'paypal' then total_amount else 0 end) as paypal_revenue,
        sum(case when payment_method = 'bank_transfer' then total_amount else 0 end) as bank_transfer_revenue,

        -- High value orders
        countif(is_high_value_order) as high_value_orders,
        sum(case when is_high_value_order then total_amount else 0 end) as high_value_revenue

    from orders
    group by 1
),

with_metrics as (
    select
        *,

        -- Calculated metrics
        case
            when gross_revenue > 0
            then round(gross_profit / gross_revenue * 100, 2)
            else 0
        end as gross_margin_pct,

        case
            when total_orders > 0
            then round(gross_profit / total_orders, 2)
            else 0
        end as profit_per_order,

        -- Running totals (window functions)
        sum(gross_revenue) over (
            order by report_date
            rows between unbounded preceding and current row
        ) as cumulative_revenue,

        -- Day over day comparison
        lag(gross_revenue, 1) over (order by report_date) as prev_day_revenue,
        lag(total_orders, 1) over (order by report_date) as prev_day_orders

    from daily_summary
),

final as (
    select
        report_date,

        -- Time dimensions
        extract(year from report_date) as report_year,
        extract(month from report_date) as report_month,
        extract(quarter from report_date) as report_quarter,
        extract(dayofweek from report_date) as day_of_week,
        format_date('%A', report_date) as day_name,

        -- Core metrics
        total_orders,
        unique_customers,
        gross_revenue,
        total_discounts,
        net_revenue,
        total_tax,
        total_shipping,
        total_cogs,
        gross_profit,
        gross_margin_pct,

        -- Order metrics
        total_items_sold,
        avg_order_value,
        avg_items_per_order,
        profit_per_order,

        -- Payment breakdown
        credit_card_revenue,
        paypal_revenue,
        bank_transfer_revenue,

        -- High value
        high_value_orders,
        high_value_revenue,

        -- Trends
        cumulative_revenue,
        prev_day_revenue,
        prev_day_orders,
        case
            when prev_day_revenue > 0
            then round((gross_revenue - prev_day_revenue) / prev_day_revenue * 100, 2)
            else null
        end as revenue_change_pct,

        current_timestamp() as dbt_updated_at

    from with_metrics
)

select * from final

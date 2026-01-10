{{
  config(
    materialized='ephemeral',
    tags=['intermediate', 'customers']
  )
}}

/*
Intermediate model: Customer Order Summary

Purpose:
  - Aggregate order metrics at the customer level
  - Calculate order counts by status
  - Compute revenue metrics per customer
  - Identify purchase patterns

Lineage:
  - Depends on: stg_customers, stg_orders
  - Used by: dim_customers, fct_customer_ltv
*/

with customers as (
    select * from {{ ref('stg_customers') }}
),

orders as (
    select * from {{ ref('stg_orders') }}
),

customer_order_summary as (
    select
        c.customer_id,
        c.email,
        c.full_name,
        c.region,
        c.segment,
        c.signup_date,

        -- Order counts
        count(distinct o.order_id) as total_orders,
        count(distinct case when o.is_completed then o.order_id end) as delivered_orders,
        count(distinct case when o.is_cancelled then o.order_id end) as cancelled_orders,
        count(distinct case when o.is_refunded then o.order_id end) as refunded_orders,

        -- Revenue metrics
        sum(case when o.is_completed then o.net_amount else 0 end) as total_spend,
        avg(case when o.is_completed then o.net_amount end) as avg_order_value,

        -- Temporal metrics
        min(o.order_date) as first_order_date,
        max(o.order_date) as last_order_date

    from customers c
    left join orders o on c.customer_id = o.customer_id
    group by 1, 2, 3, 4, 5, 6
)

select * from customer_order_summary

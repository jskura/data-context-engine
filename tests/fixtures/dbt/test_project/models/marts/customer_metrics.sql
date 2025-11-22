{{
  config(
    materialized='table',
    tags=['marts', 'metrics', 'customers'],
    meta={
      'owner': 'ContextEngine Test Suite',
      'layer': 'marts',
      'data_classification': 'test_data'
    }
  )
}}

/*
Customer Metrics Mart

Purpose:
  - Aggregate customer-level metrics for analytics
  - Join customer data with order data
  - Calculate key customer performance indicators
  - Provide denormalized view for easy querying

Lineage:
  - Depends on: stg_customers, stg_orders
  - This is a terminal model (not used by other models)

Business Logic:
  - Only includes customers with at least one order
  - Calculates total revenue, order counts, and averages
  - Identifies first and last order dates
  - Computes recency and frequency metrics

Tests:
  - Validates metric calculations
  - Ensures no duplicate customers
*/

with customers as (
  select * from {{ ref('stg_customers') }}
),

orders as (
  select * from {{ ref('stg_orders') }}
),

-- Calculate order-level metrics per customer
customer_orders as (
  select
    customer_id,

    -- Order counts
    count(*) as total_orders_actual,
    count(case when status = 'completed' then 1 end) as completed_orders,
    count(case when status = 'pending' then 1 end) as pending_orders,
    count(case when status = 'cancelled' then 1 end) as cancelled_orders,

    -- Revenue metrics
    sum(completed_amount) as total_revenue,
    avg(completed_amount) as avg_order_value,
    max(completed_amount) as max_order_value,
    min(case when completed_amount > 0 then completed_amount end) as min_order_value,

    -- Temporal metrics
    min(order_date) as first_order_date,
    max(order_date) as last_order_date,
    date_diff(max(order_date), min(order_date), day) as customer_lifespan_days

  from orders
  group by customer_id
),

-- Join with customer data and calculate final metrics
final as (
  select
    -- Customer identifiers
    c.customer_id,
    c.customer_name,
    c.email,  -- PII
    c.country,
    c.country_code,
    c.customer_segment,

    -- Customer attributes
    c.signup_date,
    c.total_orders as total_orders_from_source,
    c.lifetime_value as lifetime_value_from_source,

    -- Calculated order metrics
    coalesce(o.total_orders_actual, 0) as total_orders_calculated,
    coalesce(o.completed_orders, 0) as completed_orders,
    coalesce(o.pending_orders, 0) as pending_orders,
    coalesce(o.cancelled_orders, 0) as cancelled_orders,

    -- Revenue metrics
    coalesce(o.total_revenue, 0) as total_revenue,
    coalesce(o.avg_order_value, 0) as avg_order_value,
    coalesce(o.max_order_value, 0) as max_order_value,
    coalesce(o.min_order_value, 0) as min_order_value,

    -- Temporal metrics
    o.first_order_date,
    o.last_order_date,
    coalesce(o.customer_lifespan_days, 0) as customer_lifespan_days,

    -- Recency metric
    date_diff(current_date(), o.last_order_date, day) as days_since_last_order,

    -- Customer status
    case
      when o.total_orders_actual is null then 'No Orders'
      when date_diff(current_date(), o.last_order_date, day) <= 30 then 'Active'
      when date_diff(current_date(), o.last_order_date, day) <= 90 then 'At Risk'
      else 'Churned'
    end as customer_status,

    -- Metadata
    current_timestamp() as _dbt_loaded_at

  from customers c
  left join customer_orders o
    on c.customer_id = o.customer_id

  -- Only include customers (even if they have no orders)
  where c.customer_id is not null
)

select * from final

/*
Column Descriptions:
  - customer_id: Unique customer identifier (PK)
  - customer_name: Full name of customer
  - email: Email address (PII)
  - country/country_code: Customer country information
  - customer_segment: Value segment (High/Medium/Low Value)
  - signup_date: When customer signed up
  - total_orders_from_source: Order count from source (may be stale)
  - lifetime_value_from_source: LTV from source (may be stale)
  - total_orders_calculated: Actual order count (calculated)
  - completed_orders: Count of completed orders
  - pending_orders: Count of pending orders
  - cancelled_orders: Count of cancelled orders
  - total_revenue: Sum of completed order amounts
  - avg_order_value: Average value of completed orders
  - max_order_value: Highest completed order amount
  - min_order_value: Lowest completed order amount
  - first_order_date: Date of first order
  - last_order_date: Date of most recent order
  - customer_lifespan_days: Days between first and last order
  - days_since_last_order: Days since last order (recency)
  - customer_status: Active/At Risk/Churned based on recency
  - _dbt_loaded_at: When this record was loaded by dbt

This model demonstrates:
  - Multi-table lineage (customers + orders)
  - Complex aggregations and calculations
  - PII handling in marts layer
  - Business logic implementation in dbt
*/

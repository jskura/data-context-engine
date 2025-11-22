{{
  config(
    materialized='table',
    tags=['marts', 'orders'],
    meta={
      'owner': 'ContextEngine Test Suite',
      'layer': 'marts',
      'data_classification': 'test_data'
    }
  )
}}

/*
Order Summary Mart

Purpose:
  - Provide denormalized view of orders with customer and product details
  - Enable easy querying for order analysis
  - Join all three core entities (orders, customers, products)
  - Calculate order-level derived fields

Lineage:
  - Depends on: stg_orders, stg_customers, stg_products
  - This is a terminal model (not used by other models)

Business Logic:
  - Includes all orders (completed, pending, cancelled)
  - Enriches with customer and product information
  - Adds profitability estimates based on product category

Tests:
  - Validates join completeness
  - Ensures no orphaned orders
*/

with orders as (
  select * from {{ ref('stg_orders') }}
),

customers as (
  select * from {{ ref('stg_customers') }}
),

products as (
  select * from {{ ref('stg_products') }}
),

-- Join all entities
enriched_orders as (
  select
    -- Order identifiers
    o.order_id,
    o.order_date,
    o.status,
    o.amount,

    -- Customer information
    o.customer_id,
    c.customer_name,
    c.email,  -- PII
    c.country,
    c.customer_segment,

    -- Product information
    o.product_id,
    p.product_name,
    p.category,
    p.price as product_list_price,
    p.price_tier,
    p.category_group,
    p.in_stock as product_in_stock,

    -- Order flags
    o.is_cancelled,
    o.is_pending,
    o.completed_amount,

    -- Date components
    o.order_year,
    o.order_month,
    o.order_day,
    o.order_month_key,

    -- Derived fields
    case
      when o.amount > p.price then o.amount - p.price
      else 0
    end as revenue_above_list_price,

    case
      when p.category = 'Electronics' then o.completed_amount * 0.25
      when p.category = 'Books' then o.completed_amount * 0.40
      when p.category = 'Furniture' then o.completed_amount * 0.30
      when p.category = 'Clothing' then o.completed_amount * 0.35
      else o.completed_amount * 0.20
    end as estimated_profit,

    case
      when c.customer_segment = 'High Value' and o.status = 'completed' then 'VIP Order'
      when o.status = 'cancelled' then 'Lost Sale'
      when o.status = 'pending' then 'In Progress'
      else 'Standard Order'
    end as order_type,

    -- Order performance metrics
    case
      when date_diff(current_date(), o.order_date, day) > 90 then 'Historical'
      when date_diff(current_date(), o.order_date, day) > 30 then 'Recent'
      else 'Current Month'
    end as order_age_category

  from orders o
  inner join customers c
    on o.customer_id = c.customer_id
  inner join products p
    on o.product_id = p.product_id
),

-- Calculate running totals and rankings
final as (
  select
    *,

    -- Running total of revenue per customer
    sum(completed_amount) over (
      partition by customer_id
      order by order_date
      rows between unbounded preceding and current row
    ) as customer_running_revenue,

    -- Order rank per customer (by date)
    row_number() over (
      partition by customer_id
      order by order_date
    ) as customer_order_sequence,

    -- Metadata
    current_timestamp() as _dbt_loaded_at

  from enriched_orders
)

select * from final

/*
Column Descriptions:
  Order Information:
  - order_id: Unique order identifier
  - order_date: When order was placed
  - status: completed/pending/cancelled
  - amount: Order amount

  Customer Information:
  - customer_id: Customer identifier
  - customer_name: Customer name
  - email: Customer email (PII)
  - country: Customer country
  - customer_segment: High/Medium/Low Value

  Product Information:
  - product_id: Product identifier
  - product_name: Product name
  - category: Product category
  - product_list_price: Standard product price
  - price_tier: Premium/Standard/Budget
  - category_group: Tech/Media/General
  - product_in_stock: Current inventory status

  Calculated Fields:
  - revenue_above_list_price: Difference between order and list price
  - estimated_profit: Category-based profit estimate
  - order_type: VIP Order/Lost Sale/In Progress/Standard Order
  - order_age_category: Historical/Recent/Current Month
  - customer_running_revenue: Cumulative revenue per customer
  - customer_order_sequence: Order number for this customer

This model demonstrates:
  - Three-way join (orders, customers, products)
  - Complex window functions
  - Business logic implementation
  - PII propagation through joins
  - Derived metrics and categorizations
*/

{{
  config(
    materialized='table',
    tags=['intermediate', 'product', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'intermediate',
      'domain': 'product',
      'description': 'Product performance metrics aggregated from order items'
    }
  )
}}

/*
Intermediate model: Product Performance

Purpose:
  - Calculate product sales performance metrics
  - Enable product promotion analysis
  - Aggregate from order items

Path Demonstration:
  - "Which products should we promote?" requires traversing:
    glossary → dim_products → int_product_performance → stg_order_items → raw_order_items

Lineage:
  - Depends on: stg_order_items, stg_orders, int_product_category
  - Used by: dim_products
*/

with order_items as (
    select * from {{ ref('stg_order_items') }}
),

orders as (
    select * from {{ ref('stg_orders') }}
),

product_category as (
    select * from {{ ref('int_product_category') }}
),

-- Join order items with order info
order_item_details as (
    select
        oi.product_id,
        oi.quantity,
        oi.unit_price,
        oi.line_total,
        o.order_date,
        o.status as order_status,
        o.customer_id
    from order_items oi
    inner join orders o on oi.order_id = o.order_id
),

-- Aggregate performance metrics
product_metrics as (
    select
        product_id,

        -- Volume metrics
        count(*) as total_order_lines,
        sum(quantity) as total_units_sold,
        count(distinct customer_id) as unique_customers,

        -- Revenue metrics
        sum(line_total) as total_revenue,
        avg(line_total) as avg_line_value,
        avg(unit_price) as avg_selling_price,

        -- Completed orders only
        sum(case when order_status = 'completed' then line_total else 0 end) as completed_revenue,
        sum(case when order_status = 'refunded' then line_total else 0 end) as refunded_revenue,

        -- Time-based metrics
        min(order_date) as first_sale_date,
        max(order_date) as last_sale_date,

        -- Recent performance (last 30 days)
        sum(case when order_date >= date_sub(current_date(), interval 30 day)
            then line_total else 0 end) as revenue_last_30d,
        sum(case when order_date >= date_sub(current_date(), interval 30 day)
            then quantity else 0 end) as units_last_30d

    from order_item_details
    group by product_id
),

-- Join with product/category info
final as (
    select
        pm.product_id,
        pc.product_name,
        pc.primary_category,
        pc.full_category_path,
        pc.price as list_price,
        pc.cost,

        -- Sales metrics
        pm.total_order_lines,
        pm.total_units_sold,
        pm.unique_customers,
        pm.total_revenue,
        pm.avg_line_value,
        pm.avg_selling_price,
        pm.completed_revenue,
        pm.refunded_revenue,

        -- Derived metrics
        round(pm.total_revenue / nullif(pm.unique_customers, 0), 2) as revenue_per_customer,
        round(pm.refunded_revenue / nullif(pm.total_revenue, 0) * 100, 2) as refund_rate_pct,

        -- Profit metrics
        round((pm.avg_selling_price - pc.cost) / nullif(pm.avg_selling_price, 0) * 100, 2) as gross_margin_pct,

        -- Recent performance
        pm.revenue_last_30d,
        pm.units_last_30d,
        pm.first_sale_date,
        pm.last_sale_date,

        -- Performance tier
        case
            when pm.total_revenue >= 100000 then 'star'
            when pm.total_revenue >= 50000 then 'cash_cow'
            when pm.revenue_last_30d / nullif(pm.total_revenue, 0) > 0.3 then 'rising'
            when pm.revenue_last_30d = 0 then 'declining'
            else 'stable'
        end as performance_tier

    from product_metrics pm
    left join product_category pc on pm.product_id = pc.product_id
)

select
    *,
    current_timestamp() as _dbt_loaded_at
from final

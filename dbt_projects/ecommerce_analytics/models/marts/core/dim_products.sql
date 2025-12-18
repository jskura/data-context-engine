{{
    config(
        materialized='table',
        description='Product dimension table with performance metrics',
        tags=['core', 'dimension']
    )
}}

/*
    Dimension: Products

    Product master data enriched with sales performance metrics.

    **Business Use Cases**:
    - Product performance analysis
    - Inventory planning
    - Category management
    - Margin analysis

    Grain: One row per product
*/

with products as (
    select * from {{ ref('stg_products') }}
),

product_sales as (
    select
        product_id,
        count(distinct order_id) as orders_with_product,
        sum(quantity) as total_units_sold,
        sum(net_line_total) as total_revenue,
        sum(line_profit) as total_profit,
        avg(unit_price) as avg_selling_price,
        min(order_date) as first_sale_date,
        max(order_date) as last_sale_date
    from {{ ref('int_order_items_enriched') }}
    where order_status = 'delivered'
    group by 1
),

final as (
    select
        -- Surrogate key
        {{ dbt_utils.generate_surrogate_key(['p.product_id']) }} as product_key,

        -- Natural key
        p.product_id,

        -- Product attributes
        p.product_name,
        p.category,
        p.subcategory,
        p.brand,

        -- Pricing
        p.current_price,
        p.unit_cost,
        p.gross_profit,
        p.gross_margin_pct,
        p.price_tier,

        -- Status
        p.is_active,
        p.product_status,
        p.product_created_at,

        -- Sales metrics
        coalesce(ps.orders_with_product, 0) as orders_with_product,
        coalesce(ps.total_units_sold, 0) as total_units_sold,
        coalesce(ps.total_revenue, 0) as total_revenue,
        coalesce(ps.total_profit, 0) as total_profit,
        ps.avg_selling_price,
        ps.first_sale_date,
        ps.last_sale_date,

        -- Performance tier
        case
            when coalesce(ps.total_revenue, 0) >= 10000 then 'Top Performer'
            when coalesce(ps.total_revenue, 0) >= 1000 then 'Strong Performer'
            when coalesce(ps.total_revenue, 0) > 0 then 'Regular'
            else 'No Sales'
        end as performance_tier,

        -- Has sales
        coalesce(ps.total_units_sold, 0) > 0 as has_sales,

        -- Metadata
        current_timestamp() as dbt_updated_at

    from products p
    left join product_sales ps on p.product_id = ps.product_id
)

select * from final

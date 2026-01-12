{{
  config(
    materialized='table',
    tags=['intermediate', 'product', 'complex_demo'],
    meta={
      'owner': 'ContextEngine Demo',
      'layer': 'intermediate',
      'domain': 'product',
      'description': 'Product with full category hierarchy from bridge table'
    }
  )
}}

/*
Intermediate model: Product Category Mapping

Purpose:
  - Join products with categories through bridge table (xref_p2c)
  - Build category hierarchy for products
  - Demonstrate traversal through non-obvious bridge tables

Path Demonstration:
  - Product queries need to traverse: xref_p2c → lkp_categories
  - Non-obvious join path for NL2SQL

Lineage:
  - Depends on: stg_products, stg_product_categories, stg_categories
  - Used by: dim_products, int_product_performance
*/

with products as (
    select * from {{ ref('stg_products') }}
),

product_categories as (
    select * from {{ ref('stg_product_categories') }}
),

categories as (
    select * from {{ ref('stg_categories') }}
),

-- Get primary category for each product
primary_categories as (
    select
        pc.product_id,
        pc.category_id,
        c.category_name,
        c.category_level,
        c.parent_category_id
    from product_categories pc
    inner join categories c on pc.category_id = c.category_id
    where pc.is_primary = true
),

-- Get parent category names for hierarchy
category_hierarchy as (
    select
        pc.product_id,
        pc.category_name as primary_category,
        pc.category_level as primary_level,

        -- Build hierarchy by joining to parent
        parent.category_name as parent_category,
        grandparent.category_name as grandparent_category,

        -- Full category path
        concat(
            coalesce(grandparent.category_name, ''),
            case when grandparent.category_name is not null then ' > ' else '' end,
            coalesce(parent.category_name, ''),
            case when parent.category_name is not null then ' > ' else '' end,
            pc.category_name
        ) as full_category_path

    from primary_categories pc
    left join categories parent on pc.parent_category_id = parent.category_id
    left join categories grandparent on parent.parent_category_id = grandparent.category_id
),

-- Count all categories per product
category_counts as (
    select
        product_id,
        count(*) as category_count
    from product_categories
    group by product_id
),

-- Final join with products
final as (
    select
        p.product_id,
        p.product_name,
        p.sku,
        p.price,
        p.cost,
        p.is_active,

        -- Category info
        ch.primary_category,
        ch.parent_category,
        ch.grandparent_category,
        ch.full_category_path,
        ch.primary_level as category_depth,

        -- Multi-category indicator
        coalesce(cc.category_count, 0) as total_categories,
        coalesce(cc.category_count, 0) > 1 as is_multi_category

    from products p
    left join category_hierarchy ch on p.product_id = ch.product_id
    left join category_counts cc on p.product_id = cc.product_id
)

select
    *,
    current_timestamp() as _dbt_loaded_at
from final

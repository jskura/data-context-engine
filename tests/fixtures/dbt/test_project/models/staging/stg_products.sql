{{
  config(
    materialized='view',
    tags=['staging', 'products'],
    meta={
      'owner': 'ContextEngine Test Suite',
      'layer': 'staging',
      'data_classification': 'test_data'
    }
  )
}}

/*
Staging model for products.

Purpose:
  - Clean and standardize product data from raw source
  - Add product categorization and status flags
  - Prepare product data for downstream consumption

Lineage:
  - Depends on: test_analytics.products (source)
  - Used by: order_summary (mart)

Tests:
  - Validates product data quality
  - Ensures price is positive
*/

with source as (
  select * from {{ source('test_analytics', 'products') }}
),

transformed as (
  select
    -- Primary key
    product_id,

    -- Product attributes
    product_name,
    category,
    price,
    in_stock,

    -- Derived fields
    case
      when price >= 100 then 'Premium'
      when price >= 50 then 'Standard'
      else 'Budget'
    end as price_tier,

    case
      when category = 'Electronics' then 'Tech'
      when category = 'Books' then 'Media'
      else 'General'
    end as category_group,

    -- Availability flags
    case
      when in_stock then 'Available'
      else 'Out of Stock'
    end as availability_status,

    -- Metadata
    current_timestamp() as _dbt_loaded_at

  from source
)

select * from transformed

/*
Column Descriptions:
  - product_id: Unique product identifier (PK)
  - product_name: Name of the product
  - category: Product category (Electronics/Furniture/Books/Clothing)
  - price: Product price in USD
  - in_stock: Whether product is in stock (boolean)
  - price_tier: Price categorization (Premium/Standard/Budget)
  - category_group: Grouped categories (Tech/Media/General)
  - availability_status: Readable availability (Available/Out of Stock)
  - _dbt_loaded_at: When this record was loaded by dbt
*/

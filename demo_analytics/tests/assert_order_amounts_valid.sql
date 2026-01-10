/*
Singular Test: Assert Order Amounts are Valid

This test ensures that order financial calculations are consistent.
Net amount should equal: total_amount - discount_amount + tax_amount + shipping_amount

If this test fails, investigate:
1. Data quality issues in the source order data
2. Calculation errors in the staging model
3. Missing or null values in financial fields

Related models: stg_orders, fct_orders
Related metrics: Revenue, Net Revenue
*/

with orders as (
    select
        order_id,
        total_amount,
        discount_amount,
        tax_amount,
        shipping_amount,
        net_amount,
        -- Calculate expected net amount
        total_amount - coalesce(discount_amount, 0) + coalesce(tax_amount, 0) + coalesce(shipping_amount, 0) as expected_net_amount
    from {{ ref('stg_orders') }}
)

select
    order_id,
    total_amount,
    discount_amount,
    tax_amount,
    shipping_amount,
    net_amount,
    expected_net_amount,
    abs(net_amount - expected_net_amount) as difference
from orders
where abs(net_amount - expected_net_amount) > 0.01  -- Allow for small rounding differences
